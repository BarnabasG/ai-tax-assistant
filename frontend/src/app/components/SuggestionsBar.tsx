import React from "react";
import { ChevronRight } from "lucide-react";

const SUGGESTIONS = [
  "Can a business claim VAT back on legal expenses for an insurance claim?",
  "What is the VAT fraction for calculating VAT on fuel scale charges?",
  "Can holding companies register for VAT?",
  "What are the rules for PAYE settlement agreements?",
];

interface SuggestionsBarProps {
  onSelect: (suggestion: string) => void;
}

export function SuggestionsBar({ onSelect }: SuggestionsBarProps) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full max-w-2xl px-4">
      {SUGGESTIONS.map((s, i) => (
        <button
          key={i}
          onClick={() => onSelect(s)}
          className="suggestion-chip text-left"
        >
          <ChevronRight size={14} className="inline mr-1.5 text-primary/50 align-middle" />
          <span className="align-middle">{s}</span>
        </button>
      ))}
    </div>
  );
}
