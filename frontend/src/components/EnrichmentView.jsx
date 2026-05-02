import React, { useState, useEffect, useRef } from "react";
import { Loader2, Sparkles, CheckCircle2, AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { toast } from "sonner";
import axios from "axios";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export default function EnrichmentView({ sessionId, items, onEnrichmentComplete }) {
  const [status, setStatus] = useState("idle"); // idle, enriching, done, error
  const [progress, setProgress] = useState(0);
  const [enrichedItems, setEnrichedItems] = useState([]);
  const [error, setError] = useState("");
  const pollRef = useRef(null);

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const startEnrichment = async () => {
    setStatus("enriching");
    setProgress(5);

    try {
      await axios.post(`${API}/menu/${sessionId}/enrich`);
      startPolling();
    } catch (err) {
      setStatus("error");
      setError(err.response?.data?.detail || "Failed to start enrichment");
      toast.error("Failed to start enrichment");
    }
  };

  const startPolling = () => {
    let progressVal = 10;
    
    pollRef.current = setInterval(async () => {
      try {
        const response = await axios.get(`${API}/menu/${sessionId}/status`);
        const data = response.data;

        if (data.status === "enriched") {
          clearInterval(pollRef.current);
          setProgress(100);
          setEnrichedItems(data.items || []);
          setStatus("done");
          toast.success("Menu enriched with AI suggestions!");
        } else if (data.status === "enrichment_failed") {
          clearInterval(pollRef.current);
          setStatus("error");
          setError(data.error || "Enrichment failed");
          toast.error("Enrichment failed");
        } else {
          progressVal = Math.min(progressVal + Math.random() * 4, 88);
          setProgress(progressVal);
        }
      } catch (err) {
        console.warn("Polling error:", err);
      }
    }, 4000);
  };

  return (
    <div className="p-6 rounded-xl border border-stone-200 bg-white shadow-sm" data-testid="enrichment-view">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl tracking-tight font-semibold text-stone-900 font-['Outfit']">
            AI Enrichment
          </h2>
          <p className="text-sm text-stone-500 mt-1">
            Enhance descriptions, detect allergens, and suggest dietary tags across {items.length} items.
          </p>
        </div>
      </div>

      {status === "idle" && (
        <div className="text-center py-12">
          <div className="w-20 h-20 bg-gradient-to-br from-[#C2410C]/10 to-[#4D7C0F]/10 rounded-full flex items-center justify-center mx-auto mb-4">
            <Sparkles className="w-10 h-10 text-[#C2410C]" />
          </div>
          <h3 className="text-lg font-medium text-stone-800 mb-2">Ready to Enrich</h3>
          <p className="text-stone-600 mb-2 max-w-lg mx-auto">
            Our AI will analyze each item and:
          </p>
          <div className="flex flex-wrap justify-center gap-3 mb-6">
            <span className="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700">
              Enhance Descriptions
            </span>
            <span className="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-medium bg-red-50 text-red-700">
              Detect EU 14 Allergens
            </span>
            <span className="inline-flex items-center px-3 py-1.5 rounded-full text-xs font-medium bg-green-50 text-green-700">
              Suggest Dietary Tags
            </span>
          </div>
          <Button
            data-testid="start-enrichment-btn"
            onClick={startEnrichment}
            className="bg-[#C2410C] hover:bg-[#9A3412] text-white px-8 py-3 text-base"
          >
            <Sparkles className="w-4 h-4 mr-2" />
            Start AI Enrichment
          </Button>
        </div>
      )}

      {status === "enriching" && (
        <div className="text-center py-12">
          <Loader2 className="w-12 h-12 text-[#C2410C] animate-spin mx-auto mb-4" />
          <p className="text-stone-700 font-medium mb-2">Enriching your menu...</p>
          <p className="text-sm text-stone-500 mb-6">
            Analyzing {items.length} items — generating descriptions, detecting allergens, and tagging dietary info.
            This may take 1-2 minutes for large menus.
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
          <p className="text-stone-700 font-medium mb-2">Enrichment Failed</p>
          <p className="text-sm text-red-600 mb-6">{error}</p>
          <Button
            data-testid="retry-enrichment-btn"
            onClick={startEnrichment}
            className="bg-[#C2410C] hover:bg-[#9A3412] text-white"
          >
            Retry Enrichment
          </Button>
        </div>
      )}

      {status === "done" && (
        <div>
          <div className="flex items-center gap-2 mb-4 text-[#16A34A]">
            <CheckCircle2 size={20} />
            <span className="text-sm font-medium">Enrichment complete! Review suggestions in the next step.</span>
          </div>
          
          {/* Quick preview of enrichments */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
            <div className="p-4 rounded-lg bg-blue-50 border border-blue-100">
              <p className="text-xs font-semibold uppercase tracking-wider text-blue-600 mb-1">Descriptions Enhanced</p>
              <p className="text-2xl font-bold text-blue-800">
                {enrichedItems.filter(i => i.enhanced_description).length}
              </p>
            </div>
            <div className="p-4 rounded-lg bg-red-50 border border-red-100">
              <p className="text-xs font-semibold uppercase tracking-wider text-red-600 mb-1">Allergen Suggestions</p>
              <p className="text-2xl font-bold text-red-800">
                {enrichedItems.reduce((acc, i) => acc + (i.suggested_allergens?.length || 0), 0)}
              </p>
            </div>
            <div className="p-4 rounded-lg bg-green-50 border border-green-100">
              <p className="text-xs font-semibold uppercase tracking-wider text-green-600 mb-1">Dietary Tags</p>
              <p className="text-2xl font-bold text-green-800">
                {enrichedItems.reduce((acc, i) => acc + (i.suggested_dietary_tags?.length || 0), 0)}
              </p>
            </div>
          </div>

          <div className="flex justify-end">
            <Button
              data-testid="proceed-to-approve-btn"
              onClick={() => onEnrichmentComplete(enrichedItems)}
              className="bg-[#C2410C] hover:bg-[#9A3412] text-white px-6"
            >
              Review & Approve
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
