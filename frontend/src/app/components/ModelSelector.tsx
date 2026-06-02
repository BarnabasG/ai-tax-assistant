import React, { Fragment, useState } from "react";
import { ChevronDown } from "lucide-react";
import { Model } from "../lib/types";

interface ModelSelectorProps {
  models: Model[];
  selectedModel: string;
  ollamaRunning: boolean;
  onModelChange: (modelId: string) => void;
}

export function ModelSelector({
  models,
  selectedModel,
  ollamaRunning,
  onModelChange,
}: ModelSelectorProps) {
  const [dropdownOpen, setDropdownOpen] = useState(false);

  return (
    <div
      className="relative outline-none"
      tabIndex={0}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) {
          setDropdownOpen(false);
        }
      }}
    >
      <button
        type="button"
        onClick={() => setDropdownOpen(!dropdownOpen)}
        disabled={!ollamaRunning}
        className={`flex items-center justify-between w-52 bg-secondary/60 text-xs text-muted-foreground border border-border rounded-lg pl-3 pr-3 py-1.5 transition-colors focus:outline-none focus:ring-1 focus:ring-primary/40 ${
          !ollamaRunning
            ? "opacity-50 cursor-not-allowed"
            : "cursor-pointer hover:bg-secondary"
        }`}
      >
        <span className="truncate pr-2 text-foreground font-medium">
          {!ollamaRunning
            ? "No Models Available"
            : models.find((m) => m.id === selectedModel)?.name || "Select Model"}
        </span>
        <div className="flex items-center gap-1.5 flex-shrink-0 text-muted-foreground">
          {ollamaRunning &&
            models.find((m) => m.id === selectedModel)?.provider === "cloud" && (
              <span>☁️</span>
            )}
          <ChevronDown
            size={12}
            className={`transition-transform ${dropdownOpen ? "rotate-180" : ""}`}
          />
        </div>
      </button>

      {dropdownOpen && (
        <div className="absolute top-full right-0 mt-1.5 w-56 bg-card border border-border rounded-xl shadow-xl overflow-hidden z-50 animate-in fade-in zoom-in-95 duration-100">
          <div className="max-h-60 overflow-y-auto p-1">
            {ollamaRunning &&
              models.map((m, index) => {
                const showSeparator =
                  index > 0 &&
                  m.provider === "cloud" &&
                  models[index - 1].provider !== "cloud";
                return (
                  <Fragment key={m.id}>
                    {showSeparator && (
                      <div className="h-px bg-border my-1 mx-2" />
                    )}
                    <button
                      type="button"
                      onClick={() => {
                        onModelChange(m.id);
                        setDropdownOpen(false);
                      }}
                      className={`w-full flex items-center justify-between px-3 py-2 text-xs text-left rounded-md transition-colors ${
                        selectedModel === m.id
                          ? "bg-primary/10 text-primary font-medium"
                          : "text-foreground hover:bg-secondary/80"
                      }`}
                    >
                      <span className="truncate">{m.name}</span>
                      {m.provider === "cloud" && (
                        <span className="flex-shrink-0 ml-2 opacity-80">☁️</span>
                      )}
                    </button>
                  </Fragment>
                );
              })}
          </div>
        </div>
      )}
    </div>
  );
}
