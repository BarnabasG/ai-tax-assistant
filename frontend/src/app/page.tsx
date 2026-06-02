"use client";

import { useState, useCallback, useEffect } from "react";
import { PanelLeftOpen, PanelRightOpen } from "lucide-react";
import { SourceInfo, PageData, ManualGroup } from "./lib/types";
import { fetchSearch, fetchPage } from "./lib/api";
import { getSequentialCitations } from "./citations";
import { useModels } from "./hooks/useModels";
import { useChat } from "./hooks/useChat";
import { usePanelResize } from "./hooks/usePanelResize";
import { ModelSelector } from "./components/ModelSelector";
import { HistoryPanel } from "./components/HistoryPanel";
import { SearchPanel } from "./components/SearchPanel";
import { SourcePanel } from "./components/SourcePanel";
import { ChatPanel } from "./components/ChatPanel";
import React from "react";

export default function Home() {
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  const { models, selectedModel, ollamaRunning, handleModelChange } = useModels();

  const {
    messages,
    chatInput,
    setChatInput,
    isChatting,
    submitChat,
    regenerate,
    abortStream,
    sessions,
    currentSessionId,
    startNewChat,
    loadSession,
    deleteSession,
  } = useChat();

  const [historyOpen, setHistoryOpen] = useState(true);
  const [searchOpen, setSearchOpen] = useState(false);
  const [sourcePanelOpen, setSourcePanelOpen] = useState(false);

  // Search state
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<Record<string, ManualGroup>>({});
  const [isSearching, setIsSearching] = useState(false);

  // Source panel state
  const [activeSources, setActiveSources] = useState<SourceInfo[]>([]);
  const [activeSourcePage, setActiveSourcePage] = useState<PageData | null>(null);
  const [isLoadingSource, setIsLoadingSource] = useState(false);
  const [activeSourceId, setActiveSourceId] = useState<string | null>(null);

  // UI state
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);

  // Panel resizer
  const historyPanelRef = React.useRef<HTMLElement>(null);
  const searchPanelRef = React.useRef<HTMLElement>(null);
  const sourcePanelRef = React.useRef<HTMLElement>(null);

  const { historyWidth, searchWidth, sourceWidth, startDrag } = usePanelResize(
    historyPanelRef,
    searchPanelRef,
    sourcePanelRef
  );

  const performSearch = async (query: string) => {
    if (!query.trim()) return;
    setIsSearching(true);
    try {
      const data = await fetchSearch(query, 15);
      setSearchResults(data.groups || {});
    } catch (err) {
      console.error(err);
    } finally {
      setIsSearching(false);
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    await performSearch(searchQuery);
  };

  const handleBreadcrumbClick = (manualTitle: string) => {
    setSearchQuery(manualTitle);
    setSearchOpen(true);
    performSearch(manualTitle);
  };

  const loadSourcePage = useCallback(async (sectionId: string, matchedText?: string) => {
    setIsLoadingSource(true);
    setActiveSourceId(sectionId);
    setSourcePanelOpen(true);
    try {
      const data = await fetchPage(sectionId);
      
      let textToHighlight = matchedText;
      if (!textToHighlight) {
        const activeSrc = activeSources.find(s => s.section_id === sectionId);
        if (activeSrc && activeSrc.text) {
          textToHighlight = activeSrc.text;
        }
      }
      if (!textToHighlight) {
        for (const group of Object.values(searchResults)) {
          const res = group.results.find(r => r.section_id === sectionId);
          if (res && res.text) {
            textToHighlight = res.text;
            break;
          }
        }
      }
      
      setActiveSourcePage({
        ...data,
        matchedText: textToHighlight
      });
    } catch (err) {
      console.error(err);
      setActiveSourcePage(null);
    } finally {
      setIsLoadingSource(false);
    }
  }, [activeSources, searchResults]);

  const openSourcesPanel = useCallback((sources: SourceInfo[], content?: string) => {
    let sorted: SourceInfo[] = [];
    if (content) {
      const citedCodes = getSequentialCitations(content);
      sorted = [...sources].sort((a, b) => {
        const idxA = citedCodes.indexOf(a.section_id);
        const idxB = citedCodes.indexOf(b.section_id);
        
        if (idxA !== -1 && idxB !== -1) return idxA - idxB;
        if (idxA !== -1) return -1;
        if (idxB !== -1) return 1;
        return 0;
      }).map(s => {
        const citationIdx = citedCodes.indexOf(s.section_id);
        return {
          ...s,
          displayIndex: citationIdx !== -1 ? citationIdx + 1 : undefined
        };
      });
    } else {
      sorted = sources;
    }
    setActiveSources(sorted);
    setActiveSourcePage(null);
    setActiveSourceId(null);
    setSourcePanelOpen(true);
  }, []);

  const copyMessage = useCallback((msgId: string, content: string) => {
    navigator.clipboard.writeText(content);
    setCopiedMsgId(msgId);
    setTimeout(() => setCopiedMsgId(null), 2000);
  }, []);

  const handleChatSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    submitChat(chatInput, messages, selectedModel);
  };

  const handleSuggestionClick = useCallback((suggestion: string) => {
    setChatInput(suggestion);
    submitChat(suggestion, messages, selectedModel);
  }, [messages, selectedModel, submitChat, setChatInput]);

  return (
    <div className="flex h-screen overflow-hidden bg-background">
      <HistoryPanel
        isOpen={historyOpen}
        width={historyWidth}
        sessions={sessions}
        currentSessionId={currentSessionId}
        mounted={mounted}
        historyPanelRef={historyPanelRef}
        onClose={() => setHistoryOpen(false)}
        onNewChat={startNewChat}
        onLoadSession={loadSession}
        onDeleteSession={deleteSession}
        onDragStart={(e) => startDrag("history", e.clientX, historyWidth)}
      />



      <main className="flex-1 flex flex-col min-w-[300px] h-full relative z-10 bg-background overflow-hidden">
        <header className="h-14 border-b border-border flex items-center justify-between px-4 bg-card/80 backdrop-blur-sm sticky top-0 z-20">
          <div className="flex items-center gap-3">
            {!historyOpen && (
              <button onClick={() => setHistoryOpen(true)} className="action-btn" title="Open history">
                <PanelLeftOpen size={16} />
              </button>
            )}
            <div className="flex items-center gap-2">
              <img src="/logo.svg" alt="Logo" className="w-8 h-8" />
              <h1 className="text-base font-semibold text-foreground">HMRC Tax Assistant</h1>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {!searchOpen && (
              <button onClick={() => setSearchOpen(true)} className="action-btn" title="Open search">
                <PanelRightOpen size={16} />
              </button>
            )}
            <ModelSelector
              models={models}
              selectedModel={selectedModel}
              ollamaRunning={ollamaRunning}
              onModelChange={handleModelChange}
            />
          </div>
        </header>

        <ChatPanel
          messages={messages}
          chatInput={chatInput}
          isChatting={isChatting}
          ollamaRunning={ollamaRunning}
          selectedModel={selectedModel}
          setChatInput={setChatInput}
          onSubmit={handleChatSubmit}
          onStop={abortStream}
          onCopy={copyMessage}
          onRegenerate={(id) => regenerate(id, selectedModel)}
          onSourceClick={loadSourcePage}
          onViewSourcesClick={openSourcesPanel}
          copiedId={copiedMsgId}
          onSuggestionClick={handleSuggestionClick}
        />
      </main>

      <SourcePanel
        isOpen={sourcePanelOpen}
        width={sourceWidth}
        activeSources={activeSources}
        activeSourcePage={activeSourcePage}
        isLoadingSource={isLoadingSource}
        activeSourceId={activeSourceId}
        sourcePanelRef={sourcePanelRef}
        onClose={() => setSourcePanelOpen(false)}
        onSourceClick={loadSourcePage}
        onDragStart={(e) => startDrag("source", e.clientX, sourceWidth)}
        onBreadcrumbClick={handleBreadcrumbClick}
      />

      <SearchPanel
        isOpen={searchOpen}
        width={searchWidth}
        searchQuery={searchQuery}
        isSearching={isSearching}
        searchResults={searchResults}
        searchPanelRef={searchPanelRef}
        setSearchQuery={setSearchQuery}
        onSearch={handleSearch}
        onSourceClick={loadSourcePage}
        onDragStart={(e) => startDrag("search", e.clientX, searchWidth)}
        onClose={() => setSearchOpen(false)}
      />
    </div>
  );
}
