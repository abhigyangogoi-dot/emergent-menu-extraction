# Menu Ingestion Micro SaaS - PRD

## Original Problem Statement
Build a Menu Ingestion micro SaaS for digital menu solutions. Users upload existing menus (PDF, image, CSV, URL) and the system extracts, enriches, and organizes menu data with AI (GPT-5.2).

## Architecture
- **Backend**: FastAPI + MongoDB + OpenAI GPT-5.2 (via emergentintegrations)
- **Frontend**: React + Tailwind CSS + Shadcn UI
- **Database**: MongoDB (menu_sessions collection)
- **AI**: GPT-5.2 for extraction (vision + text) and enrichment
- **Background Tasks**: asyncio.ensure_future for long-running AI operations
- **Polling**: Frontend polls GET /api/menu/{session_id}/status every 3-4 seconds

## Core Requirements
- Multi-source menu upload (PDF, Image, CSV, URL)
- AI extraction: category, name, description, price, dietary_tags, ingredients, allergens, promotion_tags, in_stock, variations
- AI enrichment: enhance descriptions, suggest EU 14 allergens, suggest dietary tags
- User approval workflow with approve/reject per item/suggestion
- CSV export of final approved menu
- 99% accuracy target

## What's Been Implemented (Feb 2026)
- [x] Upload flow (PDF, Image, CSV, URL)
- [x] PDF extraction: PyPDF2 text extraction → GPT-5.2 text analysis (multi-chunk)
- [x] Image extraction: GPT-5.2 vision
- [x] CSV extraction: Direct parsing (no AI needed)
- [x] URL extraction: HTML scraping → GPT-5.2 text analysis
- [x] Background task architecture (no gateway timeouts)
- [x] Status polling endpoint for real-time progress
- [x] AI enrichment (descriptions, allergens, dietary tags)
- [x] User approval UI with per-item approve/reject
- [x] CSV export, Approve All, per-item Approve All
- [x] Step wizard UI (Upload → Extract → Enrich → Approve)
- [x] Graceful error handling (budget exceeded, partial extraction)
- [x] PDF to image fallback (pdf2image for scanned PDFs)
- [x] All tests passing (15/15 backend, frontend 100%)

## Next Tasks (P1)
1. Top up Universal Key balance for PDF/enrichment testing
2. Add inline editing in approval step
3. Session history page
4. File size validation (16MB MongoDB limit)
5. Polling timeout with user-friendly messaging
