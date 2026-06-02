import { useState, useEffect, RefObject } from "react";

export function usePanelResize(
  historyPanelRef: RefObject<HTMLElement | null>,
  searchPanelRef: RefObject<HTMLElement | null>,
  sourcePanelRef: RefObject<HTMLElement | null>
) {
  const [historyWidth, setHistoryWidth] = useState(256);
  const [searchWidth, setSearchWidth] = useState(320);
  const [sourceWidth, setSourceWidth] = useState(420);
  const [isDragging, setIsDragging] = useState<"history" | "search" | "source" | null>(null);
  const [dragStart, setDragStart] = useState<{ x: number; width: number } | null>(null);

  useEffect(() => {
    if (!isDragging || !dragStart) return;

    const handleMouseMove = (e: MouseEvent) => {
      e.preventDefault();
      const delta = e.clientX - dragStart.x;

      if (isDragging === "history" && historyPanelRef.current) {
        const newWidth = Math.max(200, Math.min(dragStart.width + delta, window.innerWidth / 2));
        historyPanelRef.current.style.width = `${newWidth}px`;
      } else if (isDragging === "search" && searchPanelRef.current) {
        const newWidth = Math.max(250, Math.min(dragStart.width - delta, window.innerWidth / 1.5));
        searchPanelRef.current.style.width = `${newWidth}px`;
      } else if (isDragging === "source" && sourcePanelRef.current) {
        const newWidth = Math.max(300, Math.min(dragStart.width - delta, window.innerWidth / 1.5));
        sourcePanelRef.current.style.width = `${newWidth}px`;
      }
    };

    const handleMouseUp = () => {
      if (isDragging === "history" && historyPanelRef.current) {
        setHistoryWidth(parseInt(historyPanelRef.current.style.width));
      } else if (isDragging === "search" && searchPanelRef.current) {
        setSearchWidth(parseInt(searchPanelRef.current.style.width));
      } else if (isDragging === "source" && sourcePanelRef.current) {
        setSourceWidth(parseInt(sourcePanelRef.current.style.width));
      }
      setIsDragging(null);
      setDragStart(null);
    };

    document.addEventListener("mousemove", handleMouseMove);
    document.addEventListener("mouseup", handleMouseUp);
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";

    return () => {
      document.removeEventListener("mousemove", handleMouseMove);
      document.removeEventListener("mouseup", handleMouseUp);
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
    };
  }, [isDragging, dragStart, historyPanelRef, searchPanelRef, sourcePanelRef]);

  const startDrag = (panel: "history" | "search" | "source", x: number, width: number) => {
    setIsDragging(panel);
    setDragStart({ x, width });
  };

  return {
    historyWidth,
    searchWidth,
    sourceWidth,
    startDrag,
  };
}
