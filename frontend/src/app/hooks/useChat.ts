import { useState, useCallback, useRef, useEffect } from "react";
import { Message, ChatSession, SourceInfo } from "../lib/types";
import { streamChat, fetchGenerateTitle } from "../lib/api";
import { useLocalStorage } from "./useLocalStorage";

let _msgIdCounter = 0;
function genId() {
  return `msg-${Date.now()}-${++_msgIdCounter}`;
}

export function useChat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [isChatting, setIsChatting] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);

  const [sessions, setSessions] = useLocalStorage<ChatSession[]>("hmrc-rag-history", []);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);

  // Sync messages into the current session
  useEffect(() => {
    if (currentSessionId && messages.length > 0) {
      const timer = setTimeout(() => {
        setSessions(prev => prev.map(s =>
          s.id === currentSessionId ? { ...s, messages, updatedAt: Date.now() } : s
        ));
      }, 500);
      return () => clearTimeout(timer);
    }
  }, [messages, currentSessionId, setSessions]);

  const startNewChat = useCallback(() => {
    setCurrentSessionId(null);
    setMessages([]);
  }, []);

  const loadSession = useCallback((id: string) => {
    const session = sessions.find(s => s.id === id);
    if (session) {
      setCurrentSessionId(id);
      setMessages(session.messages);
    }
  }, [sessions]);

  const deleteSession = useCallback((id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setSessions(prev => prev.filter(s => s.id !== id));
    if (currentSessionId === id) {
      startNewChat();
    }
  }, [currentSessionId, startNewChat, setSessions]);

  const submitChat = useCallback(async (query: string, history: Message[], model: string) => {
    if (!query.trim() || isChatting) return;
    setChatInput("");
    setIsChatting(true);

    const startTime = Date.now();

    const userMsg: Message = { id: genId(), role: "user", content: query };
    const assistantMsg: Message = { id: genId(), role: "assistant", content: "", isStreaming: true };

    const isNewSession = !currentSessionId;
    let activeSessionId = currentSessionId;
    if (isNewSession) {
      activeSessionId = genId();
      setCurrentSessionId(activeSessionId);
      const title = query.length > 30 ? query.substring(0, 30) + "..." : query;
      setSessions(prev => [{
        id: activeSessionId!,
        title,
        messages: [userMsg, assistantMsg],
        updatedAt: Date.now()
      }, ...prev]);
    }

    const newHistory = [...history, userMsg];
    setMessages([...newHistory, assistantMsg]);

    try {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
      const controller = new AbortController();
      abortControllerRef.current = controller;

      let fullResponse = "";
      let sources: SourceInfo[] = [];
      let realTokenCount = 0;
      let realEvalDuration = 0;

      for await (const data of streamChat(query, history, model, controller.signal)) {
        let hasTokenUpdate = false;
        let isDone = false;
        let finalSources: SourceInfo[] = [];

        if (data.token) {
          fullResponse += data.token;
          hasTokenUpdate = true;
        }
        if (data.sources) {
          sources = data.sources;
        }
        if (data.done_meta) {
          if (data.done_meta.eval_count) realTokenCount = data.done_meta.eval_count;
          if (data.done_meta.eval_duration) realEvalDuration = data.done_meta.eval_duration;
        }
        if (data.done) {
          finalSources = data.sources || [];
          isDone = true;
        }

        if (isDone) {
          sources = finalSources;
          const timeTakenMs = Date.now() - startTime;
          const tokensUsed = realTokenCount > 0 ? realTokenCount : Math.ceil(fullResponse.length / 4);

          let finalContent = fullResponse;
          let parsedSuggestions: string[] | undefined = undefined;
          const match = finalContent.match(/<suggestions>([\s\S]*?)<\/suggestions>/i);
          if (match) {
            parsedSuggestions = match[1].split('|').map((s: string) => s.trim()).filter(Boolean);
            finalContent = finalContent.replace(match[0], '').trim();
          }

          setMessages((prev) => {
            const updated = [...prev];
            const lastMsg = updated.pop();
            if (lastMsg) {
              updated.push({
                ...lastMsg,
                content: finalContent,
                isStreaming: false,
                sources,
                modelUsed: model,
                timeTakenMs,
                tokensUsed,
                suggestions: parsedSuggestions,
              });
            }
            return updated;
          });

          if (isNewSession) {
            fetchGenerateTitle(query, fullResponse, model).then(data => {
              if (data.title) {
                setSessions(prev => prev.map(s =>
                  s.id === activeSessionId ? { ...s, title: data.title } : s
                ));
              }
            }).catch(console.error);
          }
        } else if (hasTokenUpdate || sources.length > 0) {
          let displayContent = fullResponse;
          let tempSuggestions: string[] | undefined = undefined;
          const match = displayContent.match(/<suggestions>([\s\S]*?)<\/suggestions>/i);
          if (match) {
            tempSuggestions = match[1].split('|').map((s: string) => s.trim()).filter(Boolean);
            displayContent = displayContent.replace(match[0], '').trim();
          }

          setMessages((prev) => {
            const updated = [...prev];
            const lastMsg = updated.pop();
            if (lastMsg) {
              updated.push({
                ...lastMsg,
                content: displayContent,
                isStreaming: true,
                sources: sources.length > 0 ? sources : undefined,
                suggestions: tempSuggestions,
              });
            }
            return updated;
          });
        }
      }
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setMessages((prev) => {
          const updated = [...prev];
          const lastMsg = updated.pop();
          if (lastMsg) {
            updated.push({
              ...lastMsg,
              isStreaming: false,
            });
          }
          return updated;
        });
      } else {
        console.error(err);
        setMessages((prev) => {
          const updated = [...prev];
          const lastMsg = updated.pop();
          if (lastMsg) {
            updated.push({
              ...lastMsg,
              content: "Sorry, an error occurred while processing your request.",
              isStreaming: false,
            });
          }
          return updated;
        });
      }
    } finally {
      abortControllerRef.current = null;
      setIsChatting(false);
    }
  }, [isChatting, currentSessionId, sessions, setSessions]);

  const regenerate = useCallback((msgId: string, model: string) => {
    setMessages((prev) => {
      const idx = prev.findIndex((m) => m.id === msgId);
      if (idx < 1) return prev;
      const userMsg = prev.at(idx - 1);
      if (!userMsg || userMsg.role !== "user") return prev;

      const history = prev.slice(0, idx - 1);
      setTimeout(() => submitChat(userMsg.content, history, model), 0);
      return prev.slice(0, idx - 1);
    });
  }, [submitChat]);

  const abortStream = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
  }, []);

  return {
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
  };
}
