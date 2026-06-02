import React, { useRef, useEffect } from "react";
import { Message } from "../lib/types";
import { MessageBubble } from "./MessageBubble";
import { SuggestionsBar } from "./SuggestionsBar";
import { Send, Loader2, Square } from "lucide-react";

interface ChatPanelProps {
  messages: Message[];
  chatInput: string;
  isChatting: boolean;
  ollamaRunning: boolean;
  selectedModel: string;
  setChatInput: (val: string) => void;
  onSubmit: (e: React.FormEvent) => void;
  onStop: () => void;
  onCopy: (id: string, content: string) => void;
  onRegenerate: (id: string) => void;
  onSourceClick: (sectionId: string) => void;
  onViewSourcesClick: (sources: any[], content?: string) => void;
  copiedId: string | null;
  onSuggestionClick: (suggestion: string) => void;
}

export function ChatPanel({
  messages,
  chatInput,
  isChatting,
  ollamaRunning,
  selectedModel,
  setChatInput,
  onSubmit,
  onStop,
  onCopy,
  onRegenerate,
  onSourceClick,
  onViewSourcesClick,
  copiedId,
  onSuggestionClick,
}: ChatPanelProps) {
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (scrollContainerRef.current) {
      scrollContainerRef.current.scrollTop = scrollContainerRef.current.scrollHeight;
    }
  }, [messages]);

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-background relative min-w-0">
      <div 
        ref={scrollContainerRef}
        className="flex-1 overflow-y-auto px-4 py-6 scroll-smooth"
      >
        <div className="max-w-3xl mx-auto space-y-8 pb-4">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center mt-32 animate-in fade-in slide-in-from-bottom-4 duration-500">
              <div className="w-16 h-16 bg-primary/10 rounded-2xl flex items-center justify-center mb-6 shadow-inner">
                <img src="/logo.svg" alt="HMRC Logo" className="w-10 h-10 opacity-80" />
              </div>
              <h2 className="text-2xl font-bold text-foreground mb-3">
                How can I help with UK tax today?
              </h2>
              <p className="text-muted-foreground/80 max-w-md mb-8 text-sm">
                Ask questions about VAT, Income Tax, Corporation Tax, PAYE, and more.
                Answers are backed by official HMRC manuals and GOV.UK guidance.
              </p>
              <SuggestionsBar onSelect={onSuggestionClick} />
            </div>
          ) : (
            messages.map((msg) => (
              <MessageBubble
                key={msg.id}
                message={msg}
                onCopy={onCopy}
                onRegenerate={() => onRegenerate(msg.id)}
                onSourceClick={onSourceClick}
                onViewSourcesClick={onViewSourcesClick}
                copiedId={copiedId}
                selectedModel={selectedModel}
                onSuggestionClick={onSuggestionClick}
              />
            ))
          )}
        </div>
      </div>

      <div className="px-4 pb-4 pt-2 bg-background flex-shrink-0">
        <form onSubmit={onSubmit} className="max-w-3xl mx-auto relative">
          <input
            ref={inputRef}
            type="text"
            value={chatInput}
            onChange={(e) => setChatInput(e.target.value)}
            placeholder="Ask a tax question..."
            className="w-full bg-card border border-border rounded-2xl pl-5 pr-14 py-3.5 text-[15px] focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary/40 placeholder:text-muted-foreground/40 shadow-lg shadow-black/20 transition-all duration-200 disabled:opacity-50 disabled:bg-secondary/20"
            disabled={!ollamaRunning}
          />
          {isChatting ? (
            <button
              type="button"
              onClick={onStop}
              className="absolute right-2 top-1/2 -translate-y-1/2 w-9 h-9 flex items-center justify-center rounded-xl bg-red-500/80 text-white hover:bg-red-500 transition-all duration-150"
              title="Stop generating"
            >
              <Square size={14} fill="currentColor" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!chatInput.trim() || !ollamaRunning}
              className="absolute right-2 top-1/2 -translate-y-1/2 w-9 h-9 flex items-center justify-center rounded-xl bg-primary text-white disabled:opacity-30 disabled:bg-muted hover:bg-primary/80 transition-all duration-150"
            >
              <Send size={17} />
            </button>
          )}
        </form>
        <p className="text-center text-[11px] text-muted-foreground/40 mt-2">
          Answers are AI-generated from HMRC manuals. Always verify with the original source.
        </p>
      </div>
    </div>
  );
}
