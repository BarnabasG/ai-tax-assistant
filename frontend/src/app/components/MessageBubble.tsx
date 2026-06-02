import React, { useState } from "react";
import { Bot, Copy, Check, RefreshCw } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Message, SourceInfo } from "../lib/types";
import {
  preprocessCitations,
  isCitationHref,
  extractCitationCode,
  getSequentialCitations,
} from "../citations";

interface MessageBubbleProps {
  message: Message;
  onCopy: (id: string, content: string) => void;
  onRegenerate: (id: string) => void;
  onSourceClick: (sectionId: string) => void;
  onViewSourcesClick: (sources: SourceInfo[], content?: string) => void;
  copiedId: string | null;
  selectedModel: string;
  onSuggestionClick: (suggestion: string) => void;
}

export function MessageBubble({
  message,
  onCopy,
  onRegenerate,
  onSourceClick,
  onViewSourcesClick,
  copiedId,
  selectedModel,
  onSuggestionClick,
}: MessageBubbleProps) {
  const isUser = message.role === "user";

  const renderContent = (content: string, msgSources?: SourceInfo[]) => {
    const processed = preprocessCitations(content);
    return (
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        urlTransform={(url) => {
          if (url.startsWith("cite:")) return url;
          return url;
        }}
        components={{
          p: ({ children }) => <p className="mb-3 last:mb-0">{children}</p>,
          strong: ({ children }) => (
            <strong className="font-semibold text-foreground">
              {children}
            </strong>
          ),
          em: ({ children }) => (
            <em className="text-foreground/80">{children}</em>
          ),
          h1: ({ children }) => (
            <h1 className="text-xl font-bold mb-3 mt-4 text-foreground">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="text-lg font-bold mb-2 mt-4 text-foreground">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="text-base font-semibold mb-2 mt-3 text-foreground">
              {children}
            </h3>
          ),
          ul: ({ children }) => (
            <ul className="list-disc list-outside ml-5 mb-3 space-y-1">
              {children}
            </ul>
          ),
          ol: ({ children }) => (
            <ol className="list-decimal list-outside ml-5 mb-3 space-y-1">
              {children}
            </ol>
          ),
          li: ({ children }) => (
            <li className="text-foreground/90">{children}</li>
          ),
          code: ({ children, className }) => {
            const isBlock = className?.includes("language-");
            if (isBlock) {
              return (
                <code
                  className={`block bg-card/80 rounded-lg p-3 text-sm font-mono overflow-x-auto mb-3 ${
                    className || ""
                  }`}
                >
                  {children}
                </code>
              );
            }
            return (
              <code className="bg-card/80 rounded px-1.5 py-0.5 text-sm font-mono text-accent">
                {children}
              </code>
            );
          },
          pre: ({ children }) => <pre className="mb-3">{children}</pre>,
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-primary/40 pl-4 my-3 text-foreground/70 italic">
              {children}
            </blockquote>
          ),
          table: ({ children }) => (
            <div className="overflow-x-auto mb-3 rounded-lg border border-border">
              <table className="w-full text-sm">{children}</table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-card/80 border-b border-border">
              {children}
            </thead>
          ),
          th: ({ children }) => (
            <th className="px-3 py-2 text-left font-semibold text-foreground text-xs uppercase tracking-wider">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="px-3 py-2 border-t border-border/50 text-foreground/80">
              {children}
            </td>
          ),
          hr: () => <hr className="my-4 border-border/50" />,
          a: ({ children, href }) => {
            if (isCitationHref(href)) {
              const code = extractCitationCode(href)!;
              const isGov = code.startsWith("GOV:");

              const urlParams = new URLSearchParams(href?.split("?")[1] || "");
              const displayIndex = urlParams.get("seq");
              const isDuplicate = urlParams.get("dup") === "true";

              let title = code;
              if (isGov) {
                const src = msgSources?.find((s) => s.section_id === code);
                if (src) {
                  title = src.title;
                  if (title.includes(" - ")) {
                    title = title.split(" - ").pop()!;
                  } else if (title.includes(": ")) {
                    title = title.split(": ").pop()!;
                  }
                } else {
                  const slug = code.replace("GOV:", "");
                  const lastPart = slug.split("/").pop() || slug;
                  title = lastPart
                    .split("-")
                    .map(
                      (word) => word.charAt(0).toUpperCase() + word.slice(1)
                    )
                    .join(" ");
                }
              }

              if (isDuplicate && displayIndex) {
                return (
                  <button
                    onClick={(e) => {
                      e.preventDefault();
                      onSourceClick(code);
                    }}
                    className={
                      isGov
                        ? "citation-btn-gov-subtle font-mono text-[10px]"
                        : "citation-btn-subtle font-mono text-[10px]"
                    }
                    type="button"
                    title={title}
                  >
                    [{displayIndex}]
                  </button>
                );
              }

              return (
                <button
                  onClick={(e) => {
                    e.preventDefault();
                    onSourceClick(code);
                  }}
                  className={isGov ? "citation-btn-gov" : "citation-btn"}
                  type="button"
                >
                  {title}
                  {displayIndex && (
                    <sup className="ml-[1px] text-[9px] font-mono font-medium align-super opacity-85">
                      {displayIndex}
                    </sup>
                  )}
                </button>
              );
            }
            return (
              <a
                href={href}
                target="_blank"
                rel="noreferrer"
                className="text-primary hover:text-accent underline underline-offset-2 transition-colors"
              >
                {children}
              </a>
            );
          },
        }}
      >
        {processed}
      </ReactMarkdown>
    );
  };

  return (
    <div
      className={`group flex gap-4 ${isUser ? "flex-row-reverse" : "flex-row"}`}
    >
      <div
        className={`w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 ${
          isUser
            ? "bg-primary text-primary-foreground"
            : "bg-secondary text-secondary-foreground border border-border"
        }`}
      >
        {isUser ? <div className="text-sm font-medium">U</div> : <Bot size={18} />}
      </div>
      <div
        className={`flex-1 max-w-[85%] ${
          isUser ? "flex justify-end" : "flex flex-col items-start"
        }`}
      >
        <div
          className={`px-5 py-3.5 rounded-2xl text-[15px] leading-relaxed shadow-sm ${
            isUser
              ? "bg-primary text-primary-foreground rounded-tr-sm whitespace-pre-wrap"
              : "bg-card border border-border text-foreground rounded-tl-sm w-full"
          }`}
        >
          {isUser ? (
            message.content
          ) : (
            <div className="prose-custom max-w-none w-full">
              {message.content ? (
                renderContent(message.content, message.sources)
              ) : (
                <div className="flex items-center gap-2 text-muted-foreground">
                  <div className="w-1.5 h-1.5 rounded-full bg-primary/60 animate-bounce" />
                  <div className="w-1.5 h-1.5 rounded-full bg-primary/60 animate-bounce [animation-delay:-.3s]" />
                  <div className="w-1.5 h-1.5 rounded-full bg-primary/60 animate-bounce [animation-delay:-.5s]" />
                </div>
              )}
            </div>
          )}

          {!isUser && message.sources && message.sources.length > 0 && (
            <div className="mt-4 pt-3 border-t border-border flex items-center justify-between text-xs text-muted-foreground">
              <button
                onClick={() =>
                  onViewSourcesClick(message.sources!, message.content)
                }
                className="flex items-center gap-1.5 hover:text-primary transition-colors hover:underline hover:underline-offset-2"
              >
                <div className="flex -space-x-1">
                  {message.sources.slice(0, 3).map((s, i) => (
                    <div
                      key={s.section_id}
                      className="w-4 h-4 rounded-full bg-secondary border border-card flex items-center justify-center z-10"
                      style={{ zIndex: 10 - i }}
                    >
                      <span className="text-[8px] font-bold">
                        {s.section_id.startsWith("GOV:") ? "G" : "H"}
                      </span>
                    </div>
                  ))}
                </div>
                <span>
                  {message.sources.length} source
                  {message.sources.length === 1 ? "" : "s"}
                </span>
              </button>

              {!message.isStreaming && message.timeTakenMs && (
                <div className="flex gap-3 text-[10px] opacity-60 ml-auto">
                  <span>{(message.timeTakenMs / 1000).toFixed(1)}s</span>
                  {message.tokensUsed && (
                    <span>
                      {message.tokensUsed} tokens (
                      {Math.round(
                        message.tokensUsed / (message.timeTakenMs / 1000)
                      )}
                      /s)
                    </span>
                  )}
                  <span>{message.modelUsed || selectedModel}</span>
                </div>
              )}
            </div>
          )}

          {!isUser && message.suggestions && message.suggestions.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-4 pt-2 border-t border-border/50">
              {message.suggestions.map((sug, i) => (
                <button
                  key={i}
                  onClick={() => onSuggestionClick(sug)}
                  className="suggestion-chip !py-1.5 !px-3 !text-xs text-left"
                >
                  {sug}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Message Actions */}
        {!isUser && !message.isStreaming && message.content && (
          <div className="flex gap-2 mt-2 opacity-0 group-hover:opacity-100 transition-opacity pl-2">
            <button
              onClick={() => onCopy(message.id, message.content)}
              className="action-btn text-muted-foreground"
              title="Copy response"
            >
              {copiedId === message.id ? (
                <Check size={14} className="text-green-500" />
              ) : (
                <Copy size={14} />
              )}
            </button>
            <button
              onClick={() => onRegenerate(message.id)}
              className="action-btn text-muted-foreground"
              title="Regenerate"
            >
              <RefreshCw size={14} />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
