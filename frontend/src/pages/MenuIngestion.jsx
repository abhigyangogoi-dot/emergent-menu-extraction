import React, { useState } from "react";
import StepIndicator from "@/components/StepIndicator";
import UploadZone from "@/components/UploadZone";
import ExtractionView from "@/components/ExtractionView";
import EnrichmentView from "@/components/EnrichmentView";
import ApprovalView from "@/components/ApprovalView";

const STEPS = ["Upload", "Extract", "Enrich", "Approve"];

export default function MenuIngestion() {
  const [currentStep, setCurrentStep] = useState(0);
  const [sessionId, setSessionId] = useState(null);
  const [extractedItems, setExtractedItems] = useState([]);
  const [enrichedItems, setEnrichedItems] = useState([]);
  const [sourceName, setSourceName] = useState("");

  const handleUploadComplete = (sid, name) => {
    setSessionId(sid);
    setSourceName(name);
    setCurrentStep(1);
  };

  const handleExtractionComplete = (items) => {
    setExtractedItems(items);
    setCurrentStep(2);
  };

  const handleEnrichmentComplete = (items) => {
    setEnrichedItems(items);
    setCurrentStep(3);
  };

  const handleApprovalComplete = () => {
    // Reset for new upload
    setCurrentStep(0);
    setSessionId(null);
    setExtractedItems([]);
    setEnrichedItems([]);
    setSourceName("");
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8" data-testid="menu-ingestion-page">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-4xl tracking-tight font-bold text-stone-900 font-['Outfit']">
          Menu Ingestion
        </h1>
        <p className="text-sm text-stone-500 mt-2 font-['Manrope']">
          Upload your menu and let AI extract, enrich, and organize it in minutes.
        </p>
      </div>

      {/* Step Indicator */}
      <StepIndicator steps={STEPS} currentStep={currentStep} />

      {/* Step Content */}
      <div className="mt-8">
        {currentStep === 0 && (
          <UploadZone onUploadComplete={handleUploadComplete} />
        )}
        {currentStep === 1 && (
          <ExtractionView
            sessionId={sessionId}
            sourceName={sourceName}
            onExtractionComplete={handleExtractionComplete}
          />
        )}
        {currentStep === 2 && (
          <EnrichmentView
            sessionId={sessionId}
            items={extractedItems}
            onEnrichmentComplete={handleEnrichmentComplete}
          />
        )}
        {currentStep === 3 && (
          <ApprovalView
            sessionId={sessionId}
            items={enrichedItems}
            onApprovalComplete={handleApprovalComplete}
          />
        )}
      </div>
    </div>
  );
}
