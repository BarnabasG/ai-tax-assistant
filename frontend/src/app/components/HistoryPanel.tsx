import React, { RefObject } from "react";
import { MessageSquare, PanelLeftClose, Plus, X } from "lucide-react";
import { ChatSession } from "../lib/types";

interface HistoryPanelProps {
  isOpen: boolean;
  width: number;
  sessions: ChatSession[];
  currentSessionId: string | null;
  mounted: boolean;
  historyPanelRef: RefObject<HTMLElement | null>;
  onClose: () => void;
  onNewChat: () => void;
  onLoadSession: (id: string) => void;
  onDeleteSession: (id: string, e: React.MouseEvent) => void;
  onDragStart: (e: React.MouseEvent) => void;
}

export function HistoryPanel({
  isOpen,
  width,
  sessions,
  currentSessionId,
  mounted,
  historyPanelRef,
  onClose,
  onNewChat,
  onLoadSession,
  onDeleteSession,
  onDragStart,
}: HistoryPanelProps) {
  if (!isOpen) return null;

  return (
    <aside
      ref={historyPanelRef as any}
      className="relative flex-shrink-0 border-r border-border flex flex-col bg-card/20 animate-slide-in-left"
      style={{ width }}
    >
      <div
        onMouseDown={onDragStart}
        className="absolute top-0 right-[-3px] w-1.5 h-full cursor-col-resize hover:bg-primary/50 transition-colors z-50"
      />
      <div className="p-4 border-b border-border flex items-center justify-between">
        <h2 className="text-sm font-semibold text-foreground flex items-center gap-2">
          <MessageSquare size={15} className="text-primary" />
          Chat History
        </h2>
        <button onClick={onClose} className="action-btn" title="Close history">
          <PanelLeftClose size={16} />
        </button>
      </div>
      <div className="p-3">
        <button
          onClick={onNewChat}
          className="w-full py-2 bg-primary/10 text-primary border border-primary/20 rounded-lg text-sm font-medium hover:bg-primary/20 transition-colors flex items-center justify-center gap-2"
        >
          <Plus size={16} /> New Chat
        </button>
      </div>
      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {mounted &&
          sessions.map((s) => (
            <div
              key={s.id}
              onClick={() => onLoadSession(s.id)}
              className={`group flex items-center justify-between p-2 rounded-lg cursor-pointer transition-colors ${
                currentSessionId === s.id
                  ? "bg-secondary text-foreground"
                  : "hover:bg-secondary/50 text-muted-foreground"
              }`}
            >
              <div className="truncate text-[13px] font-medium pr-2">
                {s.title}
              </div>
              <button
                onClick={(e) => onDeleteSession(s.id, e)}
                className="opacity-0 group-hover:opacity-100 hover:text-red-400 p-1 rounded transition-all"
                title="Delete chat"
              >
                <X size={14} />
              </button>
            </div>
          ))}
        {mounted && sessions.length === 0 && (
          <div className="text-center text-xs text-muted-foreground mt-8">
            No previous chats
          </div>
        )}
      </div>
    </aside>
  );
}
