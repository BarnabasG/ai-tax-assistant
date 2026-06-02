// Shared TypeScript types for the HMRC RAG frontend

export type Section = {
  section_id: string;
  title: string;
  score?: number;
  text?: string;
};

export type ManualGroup = {
  manual_title: string;
  results: Section[];
};

export type PageData = {
  section_id: string;
  title: string;
  manual_title: string;
  text: string;
  related_pages: string[];
  gov_url: string;
  updated_at: string;
  matchedText?: string;
};

export type SourceInfo = {
  section_id: string;
  title: string;
  displayIndex?: number;
  text?: string;
};

export type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  isStreaming?: boolean;
  sources?: SourceInfo[];
  modelUsed?: string;
  timeTakenMs?: number;
  tokensUsed?: number;
  suggestions?: string[];
};

export type ChatSession = {
  id: string;
  title: string;
  messages: Message[];
  updatedAt: number;
};

export type Model = {
  id: string;
  name: string;
  provider: string;
};
