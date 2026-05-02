import React from "react";
import { Check } from "lucide-react";

export default function StepIndicator({ steps, currentStep }) {
  return (
    <div className="flex items-center w-full" data-testid="step-indicator">
      {steps.map((step, index) => (
        <React.Fragment key={step}>
          <div className="flex flex-col items-center">
            <div
              data-testid={`step-${index}`}
              className={`flex items-center justify-center w-9 h-9 rounded-full font-bold text-sm transition-all duration-300 ${
                index < currentStep
                  ? "bg-[#16A34A] text-white"
                  : index === currentStep
                  ? "bg-[#C2410C] text-white ring-4 ring-[#C2410C]/20"
                  : "border-2 border-stone-300 text-stone-400"
              }`}
            >
              {index < currentStep ? <Check size={16} /> : index + 1}
            </div>
            <span
              className={`mt-2 text-xs font-semibold tracking-wider uppercase ${
                index <= currentStep ? "text-stone-800" : "text-stone-400"
              }`}
            >
              {step}
            </span>
          </div>
          {index < steps.length - 1 && (
            <div
              className={`flex-1 h-0.5 mx-3 transition-colors duration-300 ${
                index < currentStep ? "bg-[#16A34A]" : "bg-stone-200"
              }`}
            />
          )}
        </React.Fragment>
      ))}
    </div>
  );
}
