import React, { RefObject, useState, useEffect } from "react";
import { FileText, Loader2, BookOpen, ChevronRight, X, ChevronDown, ChevronUp } from "lucide-react";
import { SourceInfo, PageData } from "../lib/types";

function highlightText(text: string, highlight: string | undefined): React.ReactNode {
  if (!highlight) return text;
  
  const trimmedText = text.trim();
  if (!trimmedText) return text;
  
  const directIndex = text.indexOf(highlight);
  if (directIndex !== -1) {
    const before = text.substring(0, directIndex);
    const match = text.substring(directIndex, directIndex + highlight.length);
    const after = text.substring(directIndex + highlight.length);
    return (
      <>
        {before}
        <mark className="bg-primary/20 text-foreground px-0.5 rounded border-b-2 border-primary/40 font-medium">
          {match}
        </mark>
        {after}
      </>
    );
  }
  
  const cleanHighlight = highlight.trim();
  const highlightIndex = text.indexOf(cleanHighlight);
  if (highlightIndex !== -1) {
    const before = text.substring(0, highlightIndex);
    const match = text.substring(highlightIndex, highlightIndex + cleanHighlight.length);
    const after = text.substring(highlightIndex + cleanHighlight.length);
    return (
      <>
        {before}
        <mark className="bg-primary/20 text-foreground px-0.5 rounded border-b-2 border-primary/40 font-medium">
          {match}
        </mark>
        {after}
      </>
    );
  }
  
  if (highlight.includes(trimmedText) && trimmedText.length > 5) {
    return (
      <mark className="bg-primary/20 text-foreground px-0.5 rounded border-b-2 border-primary/40 font-medium">
        {text}
      </mark>
    );
  }
  
  return text;
}

interface SourcePanelProps {
  isOpen: boolean;
  width: number;
  activeSources: SourceInfo[];
  activeSourcePage: PageData | null;
  isLoadingSource: boolean;
  activeSourceId: string | null;
  sourcePanelRef: RefObject<HTMLElement | null>;
  onClose: () => void;
  onSourceClick: (sectionId: string) => void;
  onDragStart: (e: React.MouseEvent) => void;
  onBreadcrumbClick?: (manualTitle: string) => void;
}

export function SourcePanel({
  isOpen,
  width,
  activeSources,
  activeSourcePage,
  isLoadingSource,
  activeSourceId,
  sourcePanelRef,
  onClose,
  onSourceClick,
  onDragStart,
  onBreadcrumbClick,
}: SourcePanelProps) {
  const [isCollapsed, setIsCollapsed] = useState(false);

  useEffect(() => {
    setIsCollapsed(false);
  }, [activeSources]);

  useEffect(() => {
    if (activeSourceId && activeSources.length > 0 && !activeSources.some(s => s.section_id === activeSourceId)) {
      setIsCollapsed(true);
    }
  }, [activeSourceId, activeSources]);

  if (!isOpen) return null;

  return (
    <aside
      ref={sourcePanelRef as any}
      className="relative flex-shrink-0 border-l border-border flex flex-col bg-card/40 animate-slide-in-right shadow-2xl z-20"
      style={{ width }}
    >
      <div
        onMouseDown={onDragStart}
        className="absolute top-0 left-[-3px] w-1.5 h-full cursor-col-resize hover:bg-primary/50 transition-colors z-50"
      />
      <div className="p-4 border-b border-border flex items-center justify-between bg-card">
        <h2 className="text-sm font-semibold text-foreground flex items-center gap-2">
          <FileText size={15} className="text-primary" />
          Sources
        </h2>
        <button onClick={onClose} className="action-btn" title="Close sources">
          <X size={16} />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto">
        {activeSources.length > 0 && (
          <div className="p-4 border-b border-border/50 bg-secondary/20">
            <button 
              onClick={() => setIsCollapsed(!isCollapsed)}
              className="w-full flex items-center justify-between group"
            >
              <h3 className="text-xs font-bold text-muted-foreground uppercase tracking-wider group-hover:text-foreground transition-colors">
                Sources
              </h3>
              {isCollapsed ? (
                <ChevronDown size={14} className="text-muted-foreground group-hover:text-foreground" />
              ) : (
                <ChevronUp size={14} className="text-muted-foreground group-hover:text-foreground" />
              )}
            </button>
            {!isCollapsed && (
              <div className="flex flex-col gap-2 mt-3">
                {activeSources.map((src) => (
                  <button
                    key={src.section_id}
                    onClick={() => onSourceClick(src.section_id)}
                    className={`text-left p-2.5 rounded-lg border transition-all flex items-start gap-2.5 ${
                      activeSourceId === src.section_id
                        ? "bg-primary/5 border-primary/30 ring-1 ring-primary/20"
                        : "bg-card border-border/50 hover:border-border hover:bg-secondary/50"
                    }`}
                  >
                    <div className="flex flex-col items-center gap-1 mt-0.5">
                      {src.displayIndex && (
                        <div className="w-4 h-4 rounded bg-primary text-primary-foreground text-[9px] font-bold flex items-center justify-center font-mono shadow-sm">
                          {src.displayIndex}
                        </div>
                      )}
                      <span
                        className={`text-[10px] font-mono px-1 rounded ${
                          activeSourceId === src.section_id
                            ? "bg-primary text-primary-foreground"
                            : "bg-secondary text-muted-foreground"
                        }`}
                      >
                        {src.section_id.startsWith("GOV:") ? "GOV.UK" : src.section_id}
                      </span>
                    </div>
                    <span className="text-[13px] text-foreground/90 font-medium leading-snug line-clamp-2 pt-0.5 flex-1">
                      {src.title}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="p-4">
          {isLoadingSource ? (
            <div className="flex flex-col items-center justify-center py-20 text-muted-foreground gap-3">
              <Loader2 size={24} className="animate-spin text-primary" />
              <p className="text-sm">Loading document...</p>
            </div>
          ) : activeSourcePage ? (
            <div className="space-y-6 animate-in fade-in duration-300">
              <div>
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground font-medium mb-3 bg-secondary/50 p-2 rounded-lg inline-flex">
                  <BookOpen size={12} className="text-primary/70" />
                  <button 
                    onClick={() => onBreadcrumbClick?.(activeSourcePage.manual_title)}
                    className="hover:text-primary transition-colors hover:underline"
                  >
                    {activeSourcePage.manual_title}
                  </button>
                  <ChevronRight size={10} />
                  <span className="text-foreground">{activeSourcePage.section_id}</span>
                </div>
                <h1 className="text-xl font-bold text-foreground leading-tight">
                  {activeSourcePage.title}
                </h1>
                {activeSourcePage.updated_at && (
                  <p className="text-[11px] text-muted-foreground mt-2">
                    Updated: {new Date(activeSourcePage.updated_at).toLocaleDateString("en-GB", {
                      day: "numeric",
                      month: "long",
                      year: "numeric",
                    })}
                  </p>
                )}
              </div>

              <div className="prose-custom text-[14px]">
                {activeSourcePage.text.split("\n\n").map((para, i) => {
                  if (para.trim().startsWith("- ")) {
                    return (
                      <ul key={i} className="list-disc list-outside ml-5 mb-4 space-y-1 text-foreground/90 font-sans">
                        {para
                          .split("\n")
                          .filter((item) => item.trim())
                          .map((item, j) => (
                            <li key={j}>
                              {highlightText(item.replace(/^- /, ""), activeSourcePage.matchedText)}
                            </li>
                          ))}
                      </ul>
                    );
                  }
                  return (
                    <p key={i} className="mb-4 text-foreground/90 leading-relaxed font-sans">
                      {highlightText(para, activeSourcePage.matchedText)}
                    </p>
                  );
                })}
              </div>

              <div className="pt-6 border-t border-border mt-8 space-y-4">
                <a
                  href={activeSourcePage.gov_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-2 text-sm text-primary hover:text-accent font-medium transition-colors bg-primary/5 hover:bg-primary/10 px-4 py-2 rounded-lg"
                >
                  View on GOV.UK <ChevronRight size={14} />
                </a>

                {activeSourcePage.related_pages?.length > 0 && (
                  <div className="bg-secondary/30 p-4 rounded-xl border border-border/50">
                    <h3 className="text-xs font-bold text-muted-foreground uppercase tracking-wider mb-3">
                      Cross References
                    </h3>
                    <div className="flex flex-wrap gap-2">
                      {activeSourcePage.related_pages.map((link) => (
                        <button
                          key={link}
                          onClick={() => onSourceClick(link)}
                          className="text-[11px] font-mono px-2.5 py-1 bg-card border border-border rounded hover:border-primary/50 hover:text-primary transition-colors shadow-sm"
                        >
                          {link}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center py-20 text-muted-foreground/60 text-center px-4">
              <div className="w-12 h-12 rounded-full bg-secondary flex items-center justify-center mb-4">
                <FileText size={20} className="text-muted-foreground" />
              </div>
              <p className="text-sm">Select a source from the chat or search to view it here.</p>
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
