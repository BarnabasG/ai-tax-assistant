import React, { RefObject } from "react";
import { Search, Loader2, Book } from "lucide-react";
import { ManualGroup } from "../lib/types";

interface SearchPanelProps {
  isOpen: boolean;
  width: number;
  searchQuery: string;
  isSearching: boolean;
  searchResults: Record<string, ManualGroup>;
  searchPanelRef: RefObject<HTMLElement | null>;
  setSearchQuery: (q: string) => void;
  onSearch: (e: React.FormEvent) => void;
  onSourceClick: (sectionId: string) => void;
  onDragStart: (e: React.MouseEvent) => void;
  onClose: () => void;
}

export function SearchPanel({
  isOpen,
  width,
  searchQuery,
  isSearching,
  searchResults,
  searchPanelRef,
  setSearchQuery,
  onSearch,
  onSourceClick,
  onDragStart,
  onClose,
}: SearchPanelProps) {
  if (!isOpen) return null;

  return (
    <aside
      ref={searchPanelRef as any}
      className="relative flex-shrink-0 border-l border-border flex flex-col bg-card/20 animate-slide-in-right"
      style={{ width }}
    >
      <div
        onMouseDown={onDragStart}
        className="absolute top-0 left-[-3px] w-1.5 h-full cursor-col-resize hover:bg-primary/50 transition-colors z-50"
      />
      <div className="p-4 border-b border-border">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-foreground flex items-center gap-2">
            <Search size={15} className="text-primary" />
            Semantic Search
          </h2>
          <button onClick={onClose} className="text-muted-foreground hover:text-foreground transition-colors p-1" title="Close search panel">
            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
          </button>
        </div>
        <form onSubmit={onSearch} className="relative">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search manuals..."
            className="w-full bg-secondary/50 border border-border rounded-lg pl-3 pr-10 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary/50 placeholder:text-muted-foreground/50 transition-all"
          />
          <button
            type="submit"
            disabled={!searchQuery.trim() || isSearching}
            className="absolute right-1 top-1/2 -translate-y-1/2 w-7 h-7 flex items-center justify-center rounded-md bg-transparent text-muted-foreground hover:text-primary transition-colors disabled:opacity-50"
          >
            {isSearching ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}
          </button>
        </form>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-4">
        {Object.entries(searchResults).map(([slug, group]) => (
          <div key={slug} className="space-y-1">
            <h3 className="text-xs font-bold text-muted-foreground uppercase tracking-wider mb-2 flex items-center gap-1.5 px-1">
              <Book size={12} />
              {group.manual_title}
            </h3>
            {group.results.map((r, i) => (
              <button
                key={`${r.section_id}-${i}`}
                onClick={() => {
                  onSourceClick(r.section_id);
                }}
                className="w-full text-left p-2.5 rounded-lg hover:bg-secondary border border-transparent hover:border-border/50 transition-all group/item"
              >
                <div className="flex justify-between items-start gap-2 mb-1">
                  <span className="text-xs font-mono text-primary bg-primary/10 px-1.5 py-0.5 rounded">
                    {r.section_id}
                  </span>
                  {r.score && (
                    <span className="text-[10px] text-muted-foreground opacity-0 group-hover/item:opacity-100 transition-opacity">
                      {r.score.toFixed(2)}
                    </span>
                  )}
                </div>
                <div className="text-[13px] text-foreground/90 font-medium leading-snug line-clamp-2">
                  {r.title}
                </div>
              </button>
            ))}
          </div>
        ))}
        {Object.keys(searchResults).length === 0 && !isSearching && searchQuery && (
          <div className="text-center text-xs text-muted-foreground mt-8">
            No results found
          </div>
        )}
      </div>
    </aside>
  );
}
