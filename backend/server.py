from fastapi import FastAPI, APIRouter, UploadFile, File, Form, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import base64
import json
import csv
import io
import re
import uuid
import tempfile
import asyncio
import aiohttp
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from PyPDF2 import PdfReader
import google.generativeai as genai

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app
app = FastAPI()
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# EU 14 Allergens reference
EU_ALLERGENS = [
    "Cereals containing gluten", "Crustaceans", "Eggs", "Fish", "Peanuts",
    "Soybeans", "Milk", "Nuts", "Celery", "Mustard", "Sesame seeds",
    "Sulphur dioxide and sulphites", "Lupin", "Molluscs"
]

DIETARY_TAGS = [
    "Vegan", "Vegetarian", "Halal", "Kosher", "Pescatarian", "Organic",
    "Regional", "Keto/Low-Carb", "High Protein", "Raw", "Jain",
    "Plant-Based", "Non-Veg", "Sugar-Free", "Non-Alcoholic", "Alcoholic", "Spicy"
]

# Load allergen database (789 ingredient-allergen mappings from EU reference)
ALLERGEN_DB = {}
try:
    with open(ROOT_DIR / 'allergen_database.json', 'r') as f:
        ALLERGEN_DB = json.load(f)
    logger.info(f"Loaded allergen database: {len(ALLERGEN_DB)} entries")
except Exception as e:
    logger.warning(f"Could not load allergen database: {e}")

# Pydantic Models
class MenuItem(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    category: str = ""
    name: str = ""
    description: str = ""
    price: str = ""
    dietary_tags: List[str] = []
    ingredients: str = ""
    allergens: List[str] = []
    promotion_tags: List[str] = []
    in_stock: bool = True
    variations: str = ""

class MenuSession(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    status: str = "uploaded"  # uploaded, extracting, extracted, enriching, enriched, approved
    source_type: str = ""  # pdf, image, csv, url
    source_name: str = ""
    items: List[Dict[str, Any]] = []
    enriched_items: List[Dict[str, Any]] = []
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class UploadResponse(BaseModel):
    session_id: str
    status: str
    message: str


def get_llm_key():
    return os.environ.get('EMERGENT_LLM_KEY', '')


def get_gemini_key():
    return os.environ.get('GEMINI_API_KEY', '')


# Configure Gemini
genai.configure(api_key=os.environ.get('GEMINI_API_KEY', ''))

# Shared thread pool for true parallel Gemini calls
import concurrent.futures
_gemini_pool = concurrent.futures.ThreadPoolExecutor(max_workers=10)


async def call_gemini(system_prompt: str, user_prompt: str, images: List[bytes] = None) -> str:
    """Call Gemini API directly. Uses shared thread pool for true parallelism."""
    
    def _sync_call():
        model = genai.GenerativeModel(
            model_name='gemini-2.5-flash',
            system_instruction=system_prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.1,
                max_output_tokens=65536,
            )
        )
        
        if images:
            parts = [user_prompt]
            for img_bytes in images:
                parts.append({"mime_type": "image/jpeg", "data": img_bytes})
            response = model.generate_content(parts)
        else:
            response = model.generate_content(user_prompt)
        
        return response.text
    
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(_gemini_pool, _sync_call)
    return result


EXTRACTION_SYSTEM_PROMPT = """You are an expert menu data extractor. Your job is to extract structured menu data from restaurant menus with 99% accuracy.

Extract ALL items from the menu into a JSON array. For each item extract:
- category: The menu section/category (e.g., "Starters", "Main Course", "Desserts", "Beverages", "Cocktails", "Soups", "Pizza", "Burgers", etc.)
- name: The item name exactly as written (preserve original language)
- description: The description if provided (keep it as-is, preserve original language)
- price: The price as shown (include currency symbol, e.g., "€12.90" or "$15.00"). If multiple sizes, put the base price here.
- ingredients: Any listed ingredients (comma-separated)
- variations: Any size/variant options with their prices (e.g., "Glass: €8, Bottle: €32" or "Small: €5, Large: €8")
- in_stock: true (default, unless marked as unavailable/sold out)
- promotion_tags: Any special labels like "New", "Popular", "Chef's Special", "Spicy", "Vegetarian"

CRITICAL RULES:
- Extract EVERY single food and drink item. Do NOT skip items.
- For beverages/drinks/cocktails, extract each one as its own item with category like "Cocktails", "Beer", "Wine", "Non-Alcoholic", "Hot Drinks", "Spirits", etc.
- Keep names EXACTLY as written in the menu (preserve Spanish, German, Italian, etc.)
- If a description includes ingredients or preparation details, capture them in the description field
- If information isn't available, leave the field as empty string or empty array
- Return ONLY valid JSON array, no markdown, no explanation, no commentary
- Prices should include the currency symbol as shown
- If allergen codes are listed (like A, B, C or 1, 2, 3), include them in a field called "allergen_codes"
- Do NOT include section headers, page numbers, or non-menu-item text

Return format:
[{"category":"...","name":"...","description":"...","price":"...","ingredients":"...","variations":"...","in_stock":true,"promotion_tags":[]}, ...]"""


ENRICHMENT_SYSTEM_PROMPT = """You are an EU-certified food safety expert specializing in allergen identification per Regulation (EU) No 1169/2011 Annex II.

## YOUR TASKS:

### 1. ENHANCE DESCRIPTIONS
- If description exists: make it appetizing (1-2 sentences max). Keep factual.
- If no description: generate one based on dish name, category, ingredients.
- NEVER invent ingredients. Only use what's stated or universally known for that dish.

### 2. IDENTIFY ALLERGENS (EU 14 mandatory allergens)
You MUST identify ALL allergens that are LIKELY present based on the dish name, ingredients, category, and your expert knowledge of how dishes are typically prepared. Use this reference:

THE EU 14 ALLERGENS:
1. Cereals containing gluten (wheat, rye, barley, oats, spelt, kamut) - Found in: bread, pasta, pizza dough, batter, soy sauce, beer, flour-based sauces, breadcrumbs, naan, tortillas, couscous
2. Crustaceans - Found in: prawns, shrimp, lobster, crab, scampi, langoustine, shrimp paste, bisque, paella
3. Eggs - Found in: mayonnaise, pasta (fresh), cakes, pancakes, quiche, custard, meringue, hollandaise, carbonara, batter, brioche
4. Fish - Found in: fish sauce (nam pla), Worcestershire sauce, caesar dressing, surimi, bouillabaisse, dashi, anchovy paste
5. Peanuts - Found in: satay sauce, pad thai, kung pao, mole sauce, some curries, trail mix
6. Soybeans - Found in: soy sauce, tofu, tempeh, miso, edamame, teriyaki, hoisin sauce, vegetable oil (often soy), lecithin (E322)
7. Milk (incl. lactose) - Found in: butter, cheese, cream, yogurt, ghee, bechamel, risotto, mashed potatoes, chocolate, naan bread, most baked goods
8. Nuts (almonds, hazelnuts, walnuts, cashews, pecans, pistachios, macadamia, Brazil nuts) - Found in: pesto, praline, marzipan, baklava, korma, some curries, granola, dukkah
9. Celery - Found in: stocks, soups, bolognese, mirepoix, stuffing, some spice mixes, Bloody Mary
10. Mustard - Found in: vinaigrettes, mayo, marinades, curry powder, sausages, pickles, BBQ sauce
11. Sesame seeds - Found in: tahini, hummus, burger buns, bagels, falafel, za'atar, Asian cooking
12. Sulphur dioxide/sulphites (>10mg/kg) - Found in: wine, dried fruits, vinegar, pickled foods, some sausages, cider, bottled lemon juice
13. Lupin - Found in: some gluten-free products, lupin flour bread/pasta
14. Molluscs - Found in: oyster sauce, calamari, mussels, clams, scallops, squid, octopus, escargot

### HIDDEN ALLERGEN PATTERNS (CRITICAL - often missed):
- Soy sauce = Gluten + Soybeans
- Teriyaki/Hoisin = Gluten + Soybeans
- Oyster sauce = Molluscs + Gluten + Soybeans
- Worcestershire sauce = Fish
- Caesar dressing = Fish (anchovies) + Eggs + Milk
- Naan bread = Gluten + Milk
- Beer/Ale/Stout = Gluten + Sulphites
- Wine/Champagne/Prosecco = Sulphites
- Cocktails with citrus juice = possibly Sulphites (bottled juice)
- Curry paste (Thai) = Crustaceans (shrimp paste) + Fish
- Pizza = Gluten + Milk
- Battered food = Gluten + possibly Eggs
- Mashed potato (restaurant) = Milk
- Risotto = Milk (butter/parmesan)
- Pesto = Nuts + Milk
- Brioche/Croissant = Gluten + Milk + Eggs
- Stock cubes = Celery + sometimes Gluten
- Chocolate = Milk + Soybeans (lecithin)
- Churros = Gluten + Eggs

### 3. SUGGEST DIETARY TAGS
From: Vegan, Vegetarian, Halal, Kosher, Pescatarian, Organic, Regional, Keto/Low-Carb, High Protein, Raw, Jain, Plant-Based, Non-Veg, Sugar-Free, Non-Alcoholic, Alcoholic, Spicy

Rules:
- Dishes with meat/poultry = Non-Veg
- Dishes with fish but no meat = Pescatarian
- Dishes with alcohol = Alcoholic
- Dishes that are clearly spicy = Spicy
- Pure vegetable/grain dishes without animal products = Vegan or Vegetarian
- Drinks without alcohol = Non-Alcoholic

## OUTPUT FORMAT:
Return ONLY a JSON array:
[{"id":"<same_id>","enhanced_description":"...","suggested_allergens":["..."],"suggested_dietary_tags":["..."]}]

## ACCURACY RULES:
- Accuracy target: 99%. When in doubt about an allergen, INCLUDE it (false positive > false negative for safety)
- Consider the ENTIRE dish preparation, not just listed ingredients
- Work in ANY language - recognize dishes regardless of menu language (German, Spanish, Italian, French, etc.)
- For cocktails/drinks: check for dairy (cream-based), gluten (beer-based), sulphites (wine), nuts (amaretto, frangelico)"""


@api_router.get("/")
async def root():
    return {"message": "Menu Ingestion API"}


@api_router.get("/menu/reference")
async def get_reference_data():
    """Return reference data for allergens and dietary tags"""
    return {
        "allergens": EU_ALLERGENS,
        "dietary_tags": DIETARY_TAGS
    }


@api_router.post("/menu/upload", response_model=UploadResponse)
async def upload_menu(
    file: Optional[UploadFile] = File(None),
    url: Optional[str] = Form(None),
    source_type: Optional[str] = Form(None)
):
    """Upload a menu file or URL for processing"""
    session_id = str(uuid.uuid4())
    
    if file:
        content = await file.read()
        filename = file.filename or "unknown"
        
        # Determine source type from file
        ext = filename.lower().split('.')[-1] if '.' in filename else ''
        if ext in ['pdf']:
            s_type = 'pdf'
        elif ext in ['png', 'jpg', 'jpeg', 'webp']:
            s_type = 'image'
        elif ext in ['csv']:
            s_type = 'csv'
        else:
            s_type = source_type or 'unknown'
        
        # Store file content as base64 in DB
        content_b64 = base64.b64encode(content).decode('utf-8')
        
        session = {
            "id": session_id,
            "status": "uploaded",
            "source_type": s_type,
            "source_name": filename,
            "file_content": content_b64,
            "items": [],
            "enriched_items": [],
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        
    elif url:
        session = {
            "id": session_id,
            "status": "uploaded",
            "source_type": "url",
            "source_name": url,
            "file_content": "",
            "url": url,
            "items": [],
            "enriched_items": [],
            "created_at": datetime.now(timezone.utc).isoformat()
        }
    else:
        raise HTTPException(status_code=400, detail="No file or URL provided")
    
    await db.menu_sessions.insert_one(session)
    
    return UploadResponse(
        session_id=session_id,
        status="uploaded",
        message=f"Menu uploaded successfully from {session['source_type']}"
    )


@api_router.post("/menu/{session_id}/extract")
async def extract_menu(session_id: str):
    """Start extraction of menu items - runs in background"""
    from asyncio import get_event_loop
    import asyncio
    
    session = await db.menu_sessions.find_one({"id": session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # If already extracting or extracted, return current status
    if session.get("status") == "extracting":
        return {"session_id": session_id, "status": "extracting", "message": "Extraction in progress"}
    if session.get("status") == "extracted":
        return {"session_id": session_id, "status": "extracted", "items": session.get("items", [])}
    
    # Update status to extracting
    await db.menu_sessions.update_one({"id": session_id}, {"$set": {"status": "extracting"}})
    
    # Run extraction in background
    asyncio.ensure_future(run_extraction(session_id, session))
    
    return {"session_id": session_id, "status": "extracting", "message": "Extraction started"}


async def run_extraction(session_id: str, session: dict):
    """Background extraction task"""
    try:
        source_type = session["source_type"]
        items = []
        
        if source_type == "csv":
            content = base64.b64decode(session["file_content"]).decode('utf-8')
            items = parse_csv_menu(content)
        elif source_type in ["image", "pdf"]:
            items = await extract_with_vision(session["file_content"], source_type)
        elif source_type == "url":
            items = await extract_from_url(session.get("url", ""))
        
        # Add IDs and ensure all fields exist
        for item in items:
            if "id" not in item:
                item["id"] = str(uuid.uuid4())
            item.setdefault("category", "")
            item.setdefault("name", "")
            item.setdefault("description", "")
            item.setdefault("price", "")
            item.setdefault("dietary_tags", [])
            item.setdefault("ingredients", "")
            item.setdefault("allergens", [])
            item.setdefault("promotion_tags", [])
            item.setdefault("in_stock", True)
            item.setdefault("variations", "")
        
        await db.menu_sessions.update_one(
            {"id": session_id},
            {"$set": {"status": "extracted", "items": items}}
        )
        logger.info(f"Extraction complete for session {session_id}: {len(items)} items")
        
    except Exception as e:
        error_msg = str(e)
        logger.error(f"Extraction error for session {session_id}: {error_msg}")
        
        # Check if it's a budget error - provide helpful message
        if "Budget has been exceeded" in error_msg or "budget" in error_msg.lower():
            error_msg = "LLM API budget exceeded. Please top up your Universal Key balance at Profile → Universal Key → Add Balance."
        
        await db.menu_sessions.update_one(
            {"id": session_id},
            {"$set": {"status": "extraction_failed", "error": error_msg}}
        )


@api_router.post("/menu/{session_id}/enrich")
async def enrich_menu(session_id: str):
    """Start AI enrichment - runs in background"""
    import asyncio
    
    session = await db.menu_sessions.find_one({"id": session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # If already enriching or enriched, return current status
    if session.get("status") == "enriching":
        return {"session_id": session_id, "status": "enriching", "message": "Enrichment in progress"}
    if session.get("status") == "enriched":
        return {"session_id": session_id, "status": "enriched", "items": session.get("enriched_items", [])}
    
    items = session.get("items", [])
    if not items:
        raise HTTPException(status_code=400, detail="No items to enrich. Run extraction first.")
    
    await db.menu_sessions.update_one({"id": session_id}, {"$set": {"status": "enriching"}})
    
    # Run enrichment in background
    asyncio.ensure_future(run_enrichment(session_id, items))
    
    return {"session_id": session_id, "status": "enriching", "message": "Enrichment started"}


async def run_enrichment(session_id: str, items: list):
    """Background enrichment task"""
    try:
        enriched_items = await enrich_with_ai(items)
        
        # Merge enriched data with original items
        enriched_map = {item["id"]: item for item in enriched_items}
        final_items = []
        
        for original in items:
            item = dict(original)
            enrichment = enriched_map.get(item["id"], {})
            
            item["enhanced_description"] = enrichment.get("enhanced_description", item.get("description", ""))
            item["suggested_allergens"] = enrichment.get("suggested_allergens", [])
            item["suggested_dietary_tags"] = enrichment.get("suggested_dietary_tags", [])
            item["allergen_approved"] = False
            item["dietary_approved"] = False
            item["description_approved"] = False
            final_items.append(item)
        
        await db.menu_sessions.update_one(
            {"id": session_id},
            {"$set": {"status": "enriched", "enriched_items": final_items}}
        )
        logger.info(f"Enrichment complete for session {session_id}: {len(final_items)} items enriched")
        
    except Exception as e:
        error_msg = str(e)
        logger.error(f"Enrichment error for session {session_id}: {error_msg}")
        
        if "Budget has been exceeded" in error_msg or "budget" in error_msg.lower():
            error_msg = "LLM API budget exceeded. Please top up your Universal Key balance at Profile → Universal Key → Add Balance."
        
        await db.menu_sessions.update_one(
            {"id": session_id},
            {"$set": {"status": "enrichment_failed", "error": error_msg}}
        )


@api_router.get("/menu/{session_id}/status")
async def get_extraction_status(session_id: str):
    """Poll for extraction/enrichment status"""
    session = await db.menu_sessions.find_one({"id": session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    status = session.get("status", "unknown")
    response = {"session_id": session_id, "status": status}
    
    if status == "extracted":
        response["items"] = session.get("items", [])
        response["item_count"] = len(session.get("items", []))
    elif status == "enriched":
        response["items"] = session.get("enriched_items", [])
        response["item_count"] = len(session.get("enriched_items", []))
    elif status in ["extraction_failed", "enrichment_failed"]:
        response["error"] = session.get("error", "Unknown error")
    
    return response


@api_router.put("/menu/{session_id}/approve")
async def approve_menu(session_id: str, approved_items: List[Dict[str, Any]]):
    """Save user-approved menu items"""
    session = await db.menu_sessions.find_one({"id": session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Save final approved items
    final_items = []
    for item in approved_items:
        final_item = {
            "id": item.get("id", str(uuid.uuid4())),
            "category": item.get("category", ""),
            "name": item.get("name", ""),
            "description": item.get("description", ""),
            "price": item.get("price", ""),
            "dietary_tags": item.get("dietary_tags", []),
            "ingredients": item.get("ingredients", ""),
            "allergens": item.get("allergens", []),
            "promotion_tags": item.get("promotion_tags", []),
            "in_stock": item.get("in_stock", True),
            "variations": item.get("variations", ""),
        }
        final_items.append(final_item)
    
    await db.menu_sessions.update_one(
        {"id": session_id},
        {"$set": {"status": "approved", "final_items": final_items}}
    )
    
    return {"session_id": session_id, "status": "approved", "item_count": len(final_items)}


@api_router.get("/menu/{session_id}")
async def get_menu_session(session_id: str):
    """Get menu session data"""
    session = await db.menu_sessions.find_one({"id": session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    # Remove large file content from response
    session.pop("file_content", None)
    return session


@api_router.get("/menu/sessions/list")
async def list_sessions():
    """List all menu sessions"""
    sessions = await db.menu_sessions.find(
        {}, {"_id": 0, "file_content": 0, "items": 0, "enriched_items": 0, "final_items": 0}
    ).sort("created_at", -1).to_list(50)
    return sessions


# Helper functions

def parse_csv_menu(content: str) -> List[Dict[str, Any]]:
    """Parse CSV content into menu items"""
    items = []
    reader = csv.DictReader(io.StringIO(content))
    
    for row in reader:
        item = {
            "id": str(uuid.uuid4()),
            "category": row.get("category", row.get("Category", "")),
            "name": row.get("name", row.get("Name", row.get("item", row.get("Item", "")))),
            "description": row.get("description", row.get("Description", "")),
            "price": row.get("price", row.get("Price", "")),
            "ingredients": row.get("ingredients", row.get("Ingredients", "")),
            "variations": row.get("variations", row.get("Variations", "")),
            "in_stock": True,
            "dietary_tags": [],
            "allergens": [],
            "promotion_tags": [],
        }
        if item["name"]:  # Only add if there's a name
            items.append(item)
    
    return items


async def extract_with_vision(file_content_b64: str, source_type: str) -> List[Dict[str, Any]]:
    """Extract menu items from image/PDF using Gemini directly"""
    if source_type == "pdf":
        return await extract_from_pdf(file_content_b64)
    else:
        # Single image
        img_bytes = base64.b64decode(file_content_b64)
        response = await call_gemini(
            EXTRACTION_SYSTEM_PROMPT,
            "Extract all menu items from this menu image. Return ONLY a valid JSON array.",
            images=[img_bytes]
        )
        return parse_json_response(response)


async def extract_from_pdf(file_content_b64: str) -> List[Dict[str, Any]]:
    """Extract menu items from PDF - optimized for speed"""
    file_bytes = base64.b64decode(file_content_b64)
    
    pdf_text = ""
    page_count = 0
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        page_count = len(reader.pages)
        for page in reader.pages:
            page_text = page.extract_text() or ""
            pdf_text += page_text + "\n---PAGE BREAK---\n"
    except Exception as e:
        logger.warning(f"PyPDF2 text extraction failed: {e}")
    
    pdf_text = clean_pdf_text(pdf_text)
    
    if len(pdf_text.strip()) > 200:
        logger.info(f"PDF text: {len(pdf_text)} chars from {page_count} pages")
        return await extract_from_pdf_text_fast(pdf_text)
    else:
        logger.info(f"Image-based PDF ({page_count} pages), using vision")
        return await extract_from_pdf_images_parallel(file_bytes)


def clean_pdf_text(text: str) -> str:
    """Clean PDF text noise"""
    lines = text.split('\n')
    cleaned = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if re.match(r'^\d+$', line):
            continue
        if re.match(r'^(page|seite)\s*\d+', line, re.IGNORECASE):
            continue
        cleaned.append(line)
    return '\n'.join(cleaned)


async def extract_from_pdf_text_fast(pdf_text: str) -> List[Dict[str, Any]]:
    """FAST parallel PDF text extraction via Gemini thread pool"""
    # 10K chunks = fast response per chunk + manageable output
    chunks = _split_into_chunks(pdf_text, max_chunk=10000)
    logger.info(f"Extraction: {len(chunks)} parallel chunks, {len(pdf_text)} chars")
    
    start = datetime.now(timezone.utc)
    tasks = [_extract_chunk_gemini(chunk, i+1, len(chunks)) for i, chunk in enumerate(chunks)]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    elapsed = (datetime.now(timezone.utc) - start).total_seconds()
    
    all_items = []
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            logger.error(f"Chunk {i+1} failed: {result}")
        else:
            all_items.extend(result)
    
    logger.info(f"Extraction done in {elapsed:.1f}s: {len(all_items)} items from {len(chunks)} chunks")
    if not all_items:
        raise Exception("All extraction chunks failed")
    return _deduplicate_items(all_items)


async def _extract_chunk_gemini(text: str, chunk_num: int, total: int) -> List[Dict[str, Any]]:
    """Extract from one chunk via Gemini in thread pool for TRUE parallelism"""
    ctx = f"(section {chunk_num} of {total})" if total > 1 else ""
    prompt = f"Extract ALL menu items from this menu text {ctx}. Return ONLY a JSON array.\n\nMenu text:\n{text}"
    response = await call_gemini(EXTRACTION_SYSTEM_PROMPT, prompt)
    items = parse_json_response(response)
    if not items:
        logger.warning(f"Chunk {chunk_num}: 0 items from {len(response)} char response")
    return items


async def extract_from_pdf_images_parallel(file_bytes: bytes) -> List[Dict[str, Any]]:
    """Vision extraction with parallel batches"""
    from pdf2image import convert_from_bytes
    
    images = convert_from_bytes(file_bytes, dpi=150, fmt='jpeg')
    logger.info(f"Vision: {len(images)} pages")
    
    batch_size = 3
    tasks = []
    for i in range(0, len(images), batch_size):
        batch = images[i:i+batch_size]
        tasks.append(_extract_img_batch_gemini(batch, i, batch_size, len(images)))
    
    results = await asyncio.gather(*tasks, return_exceptions=True)
    all_items = []
    for r in results:
        if not isinstance(r, Exception):
            all_items.extend(r)
    if not all_items:
        raise Exception("Vision extraction failed")
    return _deduplicate_items(all_items)


async def _extract_img_batch_gemini(batch_images, batch_idx, batch_size, total) -> List[Dict[str, Any]]:
    """Extract from image batch via Gemini vision"""
    img_bytes_list = []
    for img in batch_images:
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=75)
        img_bytes_list.append(buf.getvalue())
    
    s = batch_idx * batch_size + 1
    e = min(s + len(batch_images) - 1, total)
    response = await call_gemini(
        EXTRACTION_SYSTEM_PROMPT,
        f"Extract all menu items from pages {s}-{e} of {total}. Return ONLY a JSON array.",
        images=img_bytes_list
    )
    return parse_json_response(response)


def _split_into_chunks(text: str, max_chunk: int = 10000) -> List[str]:
    """Split at page breaks"""
    pages = text.split('---PAGE BREAK---')
    chunks = []
    current = ""
    for page in pages:
        if len(current) + len(page) > max_chunk and current:
            chunks.append(current)
            current = page
        else:
            current += "\n" + page if current else page
    if current:
        chunks.append(current)
    return chunks


def _deduplicate_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deduplicate by name"""
    seen = set()
    out = []
    for item in items:
        key = item.get("name", "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(item)
        elif not key:
            out.append(item)
    return out


async def extract_from_url(url: str) -> List[Dict[str, Any]]:
    """Scrape URL and extract via Gemini"""
    async with aiohttp.ClientSession() as session:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            html = await resp.text()
    
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, 'html.parser')
    for el in soup(['script', 'style', 'nav', 'footer', 'header']):
        el.decompose()
    text = soup.get_text(separator='\n', strip=True)[:15000]
    
    response = await call_gemini(
        EXTRACTION_SYSTEM_PROMPT,
        f"Extract all menu items from this website. Return ONLY a JSON array.\n\n{text}"
    )
    return parse_json_response(response)


async def enrich_with_ai(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Two-pass enrichment: 1) AI identifies ingredients 2) Database maps to allergens"""
    batch_size = 10
    batches = [items[i:i+batch_size] for i in range(0, len(items), batch_size)]
    logger.info(f"Enriching {len(items)} items in {len(batches)} parallel batches (2-pass)")
    
    tasks = [_enrich_batch_two_pass(batch) for batch in batches]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    all_enriched = []
    for i, r in enumerate(results):
        if isinstance(r, Exception):
            logger.error(f"Enrich batch {i+1} failed: {r}")
        else:
            all_enriched.extend(r)
    return all_enriched


async def _enrich_batch_two_pass(batch: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Two-pass enrichment for maximum accuracy with zero hallucination"""
    
    # PASS 1: AI identifies ingredients - VERY strict prompt
    ingredient_prompt = """You are a professional chef identifying ingredients in restaurant dishes.

CRITICAL RULES:
- ONLY list ingredients that are CERTAINLY used in this specific dish
- If ingredients are explicitly listed, use ONLY those + obvious base components
- Do NOT guess or add "possible" ingredients
- Do NOT add cooking oils unless specified (most restaurants use neutral oils)
- Do NOT add "egg" unless the dish CLEARLY requires it (batter, fresh pasta, custard, mayonnaise)
- Coconut is NOT a tree nut - do not associate it with nuts
- For cocktails: ONLY list the actual spirit, mixer, and garnish. NO eggs unless it's a sour/flip style
- For each ingredient, only list what a chef would DEFINITELY use, not what MIGHT be used
- Maximum confidence only: if you're less than 95% sure an ingredient is used, DO NOT list it

Return ONLY a JSON array:
[{"id":"<id>","identified_ingredients":["ingredient1","ingredient2",...],"enhanced_description":"<1 appetizing sentence>","dish_type":"<meat/fish/seafood/vegetarian/vegan/drink_alcoholic/drink_non_alcoholic>"}]"""

    items_text = json.dumps([{
        "id": item["id"],
        "name": item.get("name", ""),
        "category": item.get("category", ""),
        "description": item.get("description", ""),
        "ingredients": item.get("ingredients", ""),
    } for item in batch], indent=1)
    
    response = await call_gemini(ingredient_prompt, f"Identify ingredients (HIGH CONFIDENCE ONLY):\n{items_text}")
    ai_analysis = parse_json_response(response)
    
    # PASS 2: Deterministic allergen mapping
    results = []
    ai_map = {item["id"]: item for item in ai_analysis}
    
    for item in batch:
        analysis = ai_map.get(item["id"], {})
        identified_ingredients = analysis.get("identified_ingredients", [])
        enhanced_desc = analysis.get("enhanced_description", item.get("description", ""))
        dish_type = analysis.get("dish_type", "")
        
        # Also include explicitly listed ingredients from the menu
        explicit = item.get("ingredients", "")
        if explicit:
            identified_ingredients.extend([i.strip() for i in explicit.split(",")])
        
        # Deterministic allergen mapping
        allergens = _map_ingredients_to_allergens(identified_ingredients, item.get("name", ""))
        dietary_tags = _determine_dietary_tags(dish_type, allergens, item.get("category", ""), item.get("name", ""))
        
        results.append({
            "id": item["id"],
            "enhanced_description": enhanced_desc,
            "suggested_allergens": allergens,
            "suggested_dietary_tags": dietary_tags,
        })
    
    return results


def _map_ingredients_to_allergens(ingredients: List[str], item_name: str) -> List[str]:
    """Map ingredients to allergens using EU database - STRICT matching only"""
    found_allergens = set()
    
    for ingredient in ingredients:
        ing_lower = ingredient.lower().strip()
        if not ing_lower or len(ing_lower) < 2:
            continue
        
        # Direct database match (exact)
        if ing_lower in ALLERGEN_DB:
            for allergen in ALLERGEN_DB[ing_lower]:
                found_allergens.add(allergen)
            continue
        
        # Check if a database entry is a substring of the ingredient
        # e.g., "wheat flour" in "self-raising wheat flour"
        matched = False
        for db_key, db_allergens in ALLERGEN_DB.items():
            if len(db_key) >= 3 and db_key in ing_lower:
                for allergen in db_allergens:
                    found_allergens.add(allergen)
                matched = True
                break
        if matched:
            continue
        
        # Conservative keyword-based detection (only very clear indicators)
        # These ONLY trigger when no database match was found
        if any(w == ing_lower or ing_lower.startswith(w + ' ') or ing_lower.endswith(' ' + w) for w in ['wheat', 'flour', 'bread', 'pasta', 'spaghetti', 'penne', 'noodles', 'couscous', 'semolina']):
            found_allergens.add("Cereals containing gluten")
        elif any(w == ing_lower or ing_lower.startswith(w + ' ') or ing_lower.endswith(' ' + w) for w in ['prawn', 'shrimp', 'crab', 'lobster', 'langoustine', 'scampi']):
            found_allergens.add("Crustaceans")
        elif any(w == ing_lower or w + 's' == ing_lower for w in ['egg', 'eggs']):
            found_allergens.add("Eggs")
        elif any(w == ing_lower or ing_lower.startswith(w + ' ') for w in ['salmon', 'tuna', 'cod', 'fish', 'anchovy', 'anchovies', 'sardine', 'trout', 'haddock']):
            found_allergens.add("Fish")
        elif any(w == ing_lower or ing_lower.startswith(w + ' ') for w in ['peanut', 'peanuts']):
            found_allergens.add("Peanuts")
        elif any(w == ing_lower or ing_lower.startswith(w + ' ') for w in ['soy sauce', 'soy', 'tofu', 'tempeh', 'miso', 'edamame', 'soya']):
            found_allergens.add("Soybeans")
        elif any(w == ing_lower or ing_lower.startswith(w + ' ') or ing_lower.endswith(' ' + w) for w in ['milk', 'cream', 'butter', 'cheese', 'yogurt', 'yoghurt', 'whey', 'ghee', 'mascarpone', 'mozzarella', 'parmesan', 'cheddar', 'ricotta']):
            found_allergens.add("Milk")
        elif any(w == ing_lower or ing_lower.startswith(w) for w in ['almond', 'hazelnut', 'walnut', 'cashew', 'pistachio', 'pecan', 'macadamia', 'pine nut']):
            found_allergens.add("Nuts")
        elif 'celery' in ing_lower or 'celeriac' in ing_lower:
            found_allergens.add("Celery")
        elif 'mustard' in ing_lower or 'dijon' in ing_lower:
            found_allergens.add("Mustard")
        elif 'sesame' in ing_lower or 'tahini' in ing_lower:
            found_allergens.add("Sesame seeds")
        elif any(w in ing_lower for w in ['wine', 'champagne', 'prosecco', 'cider', 'sherry', 'port', 'vermouth']):
            found_allergens.add("Sulphur dioxide and sulphites")
        elif 'lupin' in ing_lower:
            found_allergens.add("Lupin")
        elif any(w == ing_lower or ing_lower.startswith(w) for w in ['mussel', 'oyster', 'clam', 'squid', 'octopus', 'calamari', 'scallop', 'snail']):
            found_allergens.add("Molluscs")
    
    return sorted(list(found_allergens))


def _determine_dietary_tags(dish_type: str, allergens: List[str], category: str, name: str) -> List[str]:
    """Determine dietary tags based on dish type and allergens"""
    tags = []
    dt = dish_type.lower() if dish_type else ""
    cat_lower = category.lower() if category else ""
    name_lower = name.lower() if name else ""
    
    # Alcoholic / Non-Alcoholic
    if dt in ['drink_alcoholic'] or any(w in cat_lower for w in ['cocktail', 'wine', 'beer', 'spirit', 'longdrink']):
        tags.append("Alcoholic")
    elif dt in ['drink_non_alcoholic'] or any(w in cat_lower for w in ['juice', 'soft drink', 'coffee', 'tea', 'milkshake', 'smoothie']):
        tags.append("Non-Alcoholic")
    
    # Meat/Fish based
    if dt == 'meat' or any(w in name_lower for w in ['chicken', 'beef', 'pork', 'lamb', 'veal', 'duck', 'turkey', 'bacon', 'ham', 'steak', 'rib', 'sausage', 'burger']):
        tags.append("Non-Veg")
        tags.append("High Protein")
    elif dt == 'fish' or "Fish" in allergens or "Crustaceans" in allergens:
        tags.append("Pescatarian")
        tags.append("High Protein")
    elif dt == 'seafood' or "Molluscs" in allergens:
        tags.append("Pescatarian")
    
    # Vegan / Vegetarian
    if dt == 'vegan':
        tags.append("Vegan")
        tags.append("Plant-Based")
    elif dt == 'vegetarian':
        tags.append("Vegetarian")
    
    # Spicy detection
    if any(w in name_lower for w in ['spicy', 'chili', 'chilli', 'hot', 'jalapeño', 'habanero', 'sriracha', 'picante']):
        tags.append("Spicy")
    
    return tags


def parse_json_response(response: str) -> List[Dict[str, Any]]:
    """Parse JSON from AI response, handling markdown code blocks and truncation"""
    # Remove markdown code blocks if present
    cleaned = response.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split('\n')
        cleaned = '\n'.join(lines[1:])
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()
    
    # Try direct parse first
    try:
        result = json.loads(cleaned)
        if isinstance(result, list):
            return result
        elif isinstance(result, dict):
            return [result]
        return []
    except json.JSONDecodeError:
        pass
    
    # Try to find and parse JSON array
    match = re.search(r'\[[\s\S]*\]', cleaned)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    
    # Handle TRUNCATED JSON - try to fix incomplete array
    # Find the start of the array
    arr_start = cleaned.find('[')
    if arr_start >= 0:
        json_str = cleaned[arr_start:]
        # Try progressively removing trailing incomplete objects
        # Find the last complete object (ends with })
        last_brace = json_str.rfind('}')
        if last_brace > 0:
            # Try to close the array after the last complete object
            attempts = [
                json_str[:last_brace+1] + ']',  # Close after last }
            ]
            # Also try finding the second-to-last complete object
            second_last = json_str.rfind('}', 0, last_brace)
            if second_last > 0:
                attempts.append(json_str[:second_last+1] + ']')
            
            for attempt in attempts:
                try:
                    result = json.loads(attempt)
                    if isinstance(result, list) and len(result) > 0:
                        logger.info(f"Recovered {len(result)} items from truncated JSON")
                        return result
                except json.JSONDecodeError:
                    continue
    
    logger.error(f"Failed to parse JSON response: {cleaned[:300]}")
    return []


# Include router and middleware
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
