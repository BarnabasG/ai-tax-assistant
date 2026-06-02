import { useState, useEffect } from "react";
import { Model } from "../lib/types";
import { fetchModels } from "../lib/api";

export function useModels() {
  const [models, setModels] = useState<Model[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [ollamaRunning, setOllamaRunning] = useState<boolean>(true);

  useEffect(() => {
    const load = async () => {
      try {
        const data = await fetchModels();
        setOllamaRunning(data.ollama_running ?? true);
        if (data.models?.length) {
          setModels(data.models);
          const saved = localStorage.getItem("rag_model");
          if (!selectedModel) {
            if (saved && data.models.find((m: Model) => m.id === saved)) {
              setSelectedModel(saved);
            } else {
              setSelectedModel(data.models[0].id);
            }
          }
        }
      } catch (err) {
        console.error("Failed to load models:", err);
      }
    };

    load();

    const interval = setInterval(() => {
      if (!ollamaRunning) {
        load();
      }
    }, 10000);

    return () => clearInterval(interval);
  }, [ollamaRunning, selectedModel]);

  const handleModelChange = (m: string) => {
    setSelectedModel(m);
    localStorage.setItem("rag_model", m);
  };

  return {
    models,
    selectedModel,
    ollamaRunning,
    handleModelChange,
  };
}
