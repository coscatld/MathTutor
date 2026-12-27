"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/lib/i18n";
import { parseTutorLaunch, type TutorLaunch } from "./question-bank";
import { fetchStudyQuestion } from "./desktop-api";

/** Stable links carry no text, answers or tutor instructions. Old URLs still work. */
export function useBankLaunch(search: { get(name: string): string | null }) {
  const { t } = useI18n();
  const id = search.get("question");
  const revision = search.get("revision");
  const key = JSON.stringify([id, revision]);
  const [value, setValue] = useState<{ key: string; launch: TutorLaunch | null; error: string } | null>(null);
  useEffect(() => {
    if (!id || !revision) return;
    let active = true;
    void fetchStudyQuestion(id, revision).then(q => {
      if (active) setValue({ key, launch: { command: "send_message", payload: { text: q.text } }, error: "" });
    }).catch(() => {
      if (active) setValue({ key, launch: null, error: "无法打开题目，可能已修订。请返回题库重新选择。" });
    });
    return () => { active = false; };
  }, [id, revision, key]);
  if (!id) return { launch: parseTutorLaunch(search), error: "" };
  if (!revision) return { launch: null, error: t("缺少题目版本，请返回题库重新选择。") };
  return value?.key === key ? {launch:value.launch, error:t(value.error)} : { launch: null, error: "" };
}
