import React, { useState, useEffect, useRef } from "react";
import { Loader2, CheckCircle2, AlertCircle, Utensils, ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { toast } from "sonner";
import axios from "axios";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const ITEMS_PER_PAGE = 100;

export default function ExtractionView({ sessionId, sourceName, onExtractionComplete }) {
  const [status, setStatus] = useState("idle");
  const [progress, setProgress] = useState(0);
  const [items, setItems] = useState([]);
  const [error, setError] = useState("");
  const [page, setPage] = useState(0);
  const pollRef = useRef(null);

  useEffect(() => {
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, []);

  const totalPages = Math.ceil(items.length / ITEMS_PER_PAGE);
  const pagedItems = items.slice(page * ITEMS_PER_PAGE, (page + 1) * ITEMS_PER_PAGE);

  const startExtraction = async () => {
    setStatus("extracting");
    setProgress(5);
    try {
      await axios.post(`${API}/menu/${sessionId}/extract`);
      startPolling();
    } catch (err) {
      setStatus("error");
      setError(err.response?.data?.detail || "Failed to start extraction");
    }
  };

  const startPolling = () => {
    let progressVal = 10;
    let pollCount = 0;
    pollRef.current = setInterval(async () => {
      pollCount++;
      try {
        const response = await axios.get(`${API}/menu/${sessionId}/status`);
        const data = response.data;
        if (data.status === "extracted") {
          clearInterval(pollRef.current);
          setProgress(100);
          setItems(data.items || []);
          setStatus("done");
          toast.success(`Extracted ${(data.items || []).length} menu items!`);
        } else if (data.status === "extraction_failed") {
          clearInterval(pollRef.current);
          setStatus("error");
          setError(data.error || "Extraction failed");
        } else if (pollCount >= 80) {
          clearInterval(pollRef.current);
          setStatus("error");
          setError("Extraction timed out. Please try again.");
        } else {
          progressVal = Math.min(progressVal + Math.random() * 3, 92);
          setProgress(progressVal);
        }
      } catch (err) { /* keep polling */ }
    }, 3000);
  };

  return (
    <div className="p-6 rounded-xl border border-stone-200 bg-white shadow-sm" data-testid="extraction-view">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl tracking-tight font-semibold text-stone-900 font-['Outfit']">
            Menu Extraction
          </h2>
          <p className="text-sm text-stone-500 mt-1">
            Source: <span className="font-medium text-stone-700">{sourceName}</span>
          </p>
        </div>
        {status === "done" && (
          <div className="flex items-center gap-2 text-[#16A34A]">
            <CheckCircle2 size={20} />
            <span className="text-sm font-medium">{items.length} items extracted</span>
          </div>
        )}
      </div>

      {status === "idle" && (
        <div className="text-center py-12">
          <div className="w-20 h-20 bg-[#C2410C]/10 rounded-full flex items-center justify-center mx-auto mb-4">
            <Utensils className="w-10 h-10 text-[#C2410C]" />
          </div>
          <p className="text-stone-600 mb-6">
            Ready to extract menu items using AI. This may take 1-2 minutes for large menus.
          </p>
          <Button data-testid="start-extraction-btn" onClick={startExtraction}
            className="bg-[#C2410C] hover:bg-[#9A3412] text-white px-8 py-3 text-base">
            Start Extraction
          </Button>
        </div>
      )}

      {status === "extracting" && (
        <div className="text-center py-12">
          <Loader2 className="w-12 h-12 text-[#C2410C] animate-spin mx-auto mb-4" />
          <p className="text-stone-700 font-medium mb-2">Analyzing your menu...</p>
          <p className="text-sm text-stone-500 mb-6">
            AI is extracting all items, categories, and prices. Large menus (10+ pages) take 1-2 minutes.
          </p>
          <div className="max-w-md mx-auto">
            <Progress value={progress} className="h-2" />
            <p className="text-xs text-stone-400 mt-2">{Math.round(progress)}% complete</p>
          </div>
        </div>
      )}

      {status === "error" && (
        <div className="text-center py-12">
          <AlertCircle className="w-12 h-12 text-red-500 mx-auto mb-4" />
          <p className="text-stone-700 font-medium mb-2">Extraction Failed</p>
          <p className="text-sm text-red-600 mb-6">{error}</p>
          <Button data-testid="retry-extraction-btn" onClick={startExtraction}
            className="bg-[#C2410C] hover:bg-[#9A3412] text-white">
            Retry Extraction
          </Button>
        </div>
      )}

      {status === "done" && (
        <div>
          {/* Full table with pagination */}
          <div className="overflow-x-auto border border-stone-200 rounded-lg mb-4">
            <table className="w-full border-collapse text-sm" data-testid="extraction-preview-table">
              <thead className="sticky top-0 z-10">
                <tr className="bg-stone-50 border-b border-stone-200">
                  <th className="text-left px-3 py-2.5 text-xs font-semibold uppercase tracking-wider text-stone-500 w-8">#</th>
                  <th className="text-left px-3 py-2.5 text-xs font-semibold uppercase tracking-wider text-stone-500">Category</th>
                  <th className="text-left px-3 py-2.5 text-xs font-semibold uppercase tracking-wider text-stone-500">Name</th>
                  <th className="text-left px-3 py-2.5 text-xs font-semibold uppercase tracking-wider text-stone-500 max-w-[200px]">Description</th>
                  <th className="text-left px-3 py-2.5 text-xs font-semibold uppercase tracking-wider text-stone-500">Price</th>
                  <th className="text-left px-3 py-2.5 text-xs font-semibold uppercase tracking-wider text-stone-500">Ingredients</th>
                  <th className="text-left px-3 py-2.5 text-xs font-semibold uppercase tracking-wider text-stone-500">Variations</th>
                </tr>
              </thead>
              <tbody>
                {pagedItems.map((item, idx) => (
                  <tr key={item.id || idx} className="border-b border-stone-100 hover:bg-stone-50 transition-colors">
                    <td className="px-3 py-2 text-xs text-stone-400">{page * ITEMS_PER_PAGE + idx + 1}</td>
                    <td className="px-3 py-2 text-stone-600 whitespace-nowrap">{item.category}</td>
                    <td className="px-3 py-2 font-medium text-stone-900">{item.name}</td>
                    <td className="px-3 py-2 text-stone-600 max-w-[200px] truncate">{item.description}</td>
                    <td className="px-3 py-2 text-stone-800 font-medium whitespace-nowrap">{item.price}</td>
                    <td className="px-3 py-2 text-stone-600 max-w-[150px] truncate">{item.ingredients}</td>
                    <td className="px-3 py-2 text-stone-600 max-w-[120px] truncate">{item.variations}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between mb-4">
              <p className="text-xs text-stone-500">
                Showing {page * ITEMS_PER_PAGE + 1}-{Math.min((page + 1) * ITEMS_PER_PAGE, items.length)} of {items.length} items
              </p>
              <div className="flex gap-1">
                <Button variant="outline" size="sm" onClick={() => setPage(p => Math.max(0, p - 1))} disabled={page === 0}
                  className="h-8 px-2" data-testid="prev-page-btn">
                  <ChevronLeft size={14} />
                </Button>
                {Array.from({ length: totalPages }, (_, i) => (
                  <Button key={i} variant={page === i ? "default" : "outline"} size="sm"
                    onClick={() => setPage(i)}
                    className={`h-8 w-8 text-xs ${page === i ? "bg-[#C2410C] text-white" : ""}`}>
                    {i + 1}
                  </Button>
                ))}
                <Button variant="outline" size="sm" onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))} disabled={page === totalPages - 1}
                  className="h-8 px-2" data-testid="next-page-btn">
                  <ChevronRight size={14} />
                </Button>
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <Button data-testid="proceed-to-enrich-btn" onClick={() => onExtractionComplete(items)}
              className="bg-[#C2410C] hover:bg-[#9A3412] text-white px-6">
              Proceed to Enrichment
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
