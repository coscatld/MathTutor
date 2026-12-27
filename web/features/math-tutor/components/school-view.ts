"use client";

import { useEffect, useRef, useState } from "react";
import { useI18n } from "@/lib/i18n";

export function useSchoolView() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(500);
  const { locale } = useI18n();
  useEffect(() => {
    if (!ref.current || typeof ResizeObserver === "undefined") return;
    const resize = new ResizeObserver(([entry]) => setWidth(Math.max(180, Math.floor(entry.contentRect.width))));
    resize.observe(ref.current);
    return () => resize.disconnect();
  }, []);
  return { ref, width, tr: (zh: string, en: string) => locale === "en" ? en : zh };
}
