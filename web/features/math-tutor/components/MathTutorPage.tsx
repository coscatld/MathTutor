"use client";

import { productClass } from "@/styles/product-classes";

import {useI18n} from "@/lib/i18n";
import { ArrowDown, BrainCircuit, FolderOpen, Lightbulb, ChartSpline, BookOpen, PencilLine, ChevronLeft, PanelLeftClose } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useConversationScroll } from "../hooks/useConversationScroll";
import { useMathTutorSession } from "../hooks/useMathTutorSession";
import { makeSessionId } from "../lib/protocol";
import { withTutorSession } from "../lib/workspace-navigation";
import { attemptBindingIsCurrent, currentAttemptBinding, type AttemptBinding } from "../lib/attempt";
import Tooltip from "../desktop/components/Tooltip";
import ChatComposer from "./ChatComposer";
import ChoiceQuestion from "./ChoiceQuestion";
import ConnectionStatus from "./ConnectionStatus";
import TutorActionCard from "./TutorActionCard";
import TutorToolsPanel, { type ToolView } from "./TutorToolsPanel";
import { CurrentProblem } from "./TeachingContext";
import StudentNextStep, {studentActionEnabled} from "./StudentNextStep";
import TutorWelcome from "./TutorWelcome";
import NearbyPractice from "./NearbyPractice";
import { useConversationReferenceScope } from "./ConversationReferenceScope";
import dynamic from "next/dynamic";
import styles from "@/styles/workbench.module.css";
import WorkingSheet from "./WorkingSheet";
import {canGraph} from "../lib/high-school-graph";
import {useBankLaunch} from "../desktop/lib/useBankLaunch";
import type { TutorLaunch } from "../desktop/lib/question-bank";

const HighSchoolGraph = dynamic(()=>import("./HighSchoolGraph"),{ssr:false,loading:()=> <p role="status">…</p>});

export default function MathTutorPage() {
  const {t} = useI18n();
  const search = useSearchParams();
  const router = useRouter();
  const generated = useMemo(() => makeSessionId(), []);
  const sessionId = search.get("session")?.trim() || generated;
  useEffect(() => { if (!search.get("session")?.trim()) router.replace(withTutorSession(search, sessionId)); }, [router, search, sessionId]);
  const { launch, error: launchError } = useBankLaunch(search);
  const clearLaunch = useCallback(() => router.replace(`/math-tutor?session=${encodeURIComponent(sessionId)}`), [router, sessionId]);
  return <>{launchError && <p className="p-3 text-sm" role="alert">{t(launchError)}</p>}<TutorConversation key={sessionId} sessionId={sessionId} launch={launch} onLaunched={clearLaunch} initialPanel={search.get("panel") === "documents" ? "documents" : null} /></>;
}

function TutorConversation({ sessionId, launch = null, onLaunched, initialPanel = null }: { sessionId: string; launch?: TutorLaunch | null; onLaunched?: () => void; initialPanel?: ToolView | null }) {
  const {t} = useI18n();
  const { state, send, sendMessage, sendAttempt, reconnect, recover } = useMathTutorSession(sessionId);
  const referenceScope = useConversationReferenceScope(sessionId);
  const [networkSearch, setNetworkSearch] = useState(false);
  const onlineAnchor = useRef("");
  const toggleNetwork = (enabled: boolean) => { onlineAnchor.current = ""; setNetworkSearch(enabled); };
  const sendOnlineMessage = async (text: string, attachments: Parameters<typeof sendMessage>[1]) => {
    const sent = await sendMessage(text, attachments, networkSearch, onlineAnchor.current);
    if (sent && networkSearch && text.length <= 2000 && !attachments.length) onlineAnchor.current = text;
    return sent;
  };
  const [tool, setTool] = useState<ToolView | null>(initialPanel);
  useEffect(() => { if (initialPanel) setTool(initialPanel); }, [initialPanel]);
  const toolOpener = useRef<HTMLElement | null>(null);
  const [composeFocus, setComposeFocus] = useState(0);
  const [attemptBinding, setAttemptBinding] = useState<AttemptBinding | null>(null);
  const choices = useRef<HTMLElement>(null);
  const scroll = useConversationScroll(state.messages, state.pendingCommand);
  const busy = state.pendingCommand !== null;
  const connected = state.connectionStatus === "connected" && !referenceScope.blocking;
  const attemptMode = attemptBindingIsCurrent(attemptBinding, state);
  const freeAttemptCycle = useRef("");
  useEffect(() => {
    if (state.problemContext?.response_mode === "free_response" && !state.problemContext.choices
        && state.cycleId !== freeAttemptCycle.current) {
      const binding = currentAttemptBinding(state);
      if (binding) {
        freeAttemptCycle.current = state.cycleId;
        setAttemptBinding(binding);
      }
    }
  }, [state]);
  useEffect(() => { if (attemptBinding && !attemptMode) setAttemptBinding(null); }, [attemptBinding, attemptMode]);
  // Send a question-bank launch exactly once into an empty conversation, then strip the query so a refresh does not resend.
  const launched = useRef(false);
  const launchCommand = launch?.command;
  const launchText = launch?.payload.text;
  const empty = state.messages.length === 0;
  useEffect(() => {
    if (!launchCommand || !launchText || launched.current || !connected || busy) return;
    launched.current = true;
    if (empty) send(launchCommand, { text: launchText });
    onLaunched?.();
  }, [launchCommand, launchText, connected, busy, empty, send, onLaunched]);
  const closeTool = (restoreFocus = true) => { setTool(null); if (restoreFocus) toolOpener.current?.focus({ preventScroll: true }); };
  const toggleTool = (next: ToolView, opener: HTMLElement) => {
    toolOpener.current = opener;
    setTool((current) => current === next ? null : next);
  };
  const context = state.problemContext;
  const discussion = context?.lifecycle.toLowerCase() === "discussion";
  const feedback = context?.working_feedback;
  const [insertRequest, insert] = useState<{text:string}>();
  const [hidden, hide] = useState("");
  const [mobile, showMobile] = useState("");
  const problem = context?.display_text || "";
  const key = context?.problem_id || "";
  const mode = context?.help_mode ?? "hint";
  const graph = discussion && canGraph(problem);
  const visible = graph && mode !== "practice" && mode !== "hint" && hidden !== key && !tool;
  const locked = busy || !connected;
  const openBoard = () => {
    if (mode==="hint" || mode==="practice" || mode==="check") send("send_message",{text:"画图探索"});
    hide(""); showMobile(key);
  };
  const binding = currentAttemptBinding(state);
  return <div className={productClass("mt-conversation")}>
    {visible && <aside className={styles.board} aria-label={t("图形工作台")} data-mobile={mobile===key}>
      <div className={styles.boardHeader}><span>{t("图形工作台")}</span>
        <button type="button" onClick={()=>{hide(key);showMobile("");}}><PanelLeftClose size={16}/>{t("收起图形")}</button>
      </div>
      <h2 className={styles.boardTitle}>{problem}</h2>
      <HighSchoolGraph key={key} problem={problem} mode={mode}
        onInsert={value=>{insert({text:value});showMobile("");}}
        onVariant={text=>{if (!locked) {showMobile("");send("send_message",{text:"新题："+text});}}}/>
      <div className={styles.back}><button className="mt-4 inline-flex items-center gap-1 text-sm" type="button" onClick={()=>showMobile("")}><ChevronLeft size={16}/>{t("返回对话")}</button></div>
    </aside>}
    <section className={productClass("mt-chat-column")} data-empty={state.messages.length === 0 ? "true" : undefined}>
      <header className={productClass("mt-chat-header")}>
        <div className={productClass("mt-header-context")}><CurrentProblem context={state.problemContext} /></div>
        <div className={productClass("mt-header-title")}><h1 className="text-[15px] font-semibold text-[var(--foreground)]">{t("数学辅导")}</h1></div>
        <div className={productClass("mt-header-actions")}><ConnectionStatus status={state.connectionStatus} note={state.connectionNote} onReconnect={reconnect} />
          <Tooltip label={t("教学提示")} disabled={tool === "hints"}><button type="button" aria-label={t("当前教学支持与可用操作")} aria-controls={tool === "hints" ? "tutor-tools" : undefined} onClick={event => toggleTool("hints", event.currentTarget)} aria-pressed={tool === "hints"} className={productClass("mt-icon-button")}><Lightbulb className="h-4 w-4" aria-hidden="true" /></button></Tooltip>
          <Tooltip label={t("对话资料")} disabled={tool === "documents"}><button type="button" aria-label={t("当前对话的学习资料")} aria-controls={tool === "documents" ? "tutor-tools" : undefined} onClick={event => toggleTool("documents", event.currentTarget)} aria-pressed={tool === "documents"} className={productClass("mt-icon-button")}><FolderOpen className="h-4 w-4" aria-hidden="true" /></button></Tooltip>
          <Tooltip label={t("学习记忆")} disabled={tool === "memory"}><button type="button" aria-label={t("查看 Tutor 使用的学习记忆")} aria-controls={tool === "memory" ? "tutor-tools" : undefined} onClick={event => toggleTool("memory", event.currentTarget)} aria-pressed={tool === "memory"} className={productClass("mt-icon-button")}><BrainCircuit className="h-4 w-4" aria-hidden="true" /></button></Tooltip>
        </div>
      </header>
      <div className={productClass("mt-reading-region")}>
      <div ref={scroll.viewport} onScroll={scroll.onScroll} role="log" aria-live="polite" aria-label={t("辅导对话")} tabIndex={0} data-chat-scroll-root="true" className={productClass("mt-chat-log")}>
        <div ref={scroll.content} className={productClass("mt-reading-width flex flex-col gap-7")}>
          {state.messages.length === 0 ? <TutorWelcome disabled={busy || !connected} onChoose={text => send("send_message", { text })} /> : state.messages.map((message) => <TutorActionCard key={message.id} message={message} onRecover={message.id === state.messages[state.messages.length - 1]?.id && !state.pendingCommand && !referenceScope.blocking ? recover : undefined} onContinue={message.id === state.messages[state.messages.length - 1]?.id && !state.pendingCommand && !referenceScope.blocking ? () => sendOnlineMessage("继续", []) : undefined} />)}
          {busy ? <div className={productClass("mt-thinking")}><span className={productClass("mt-thinking-dots")} aria-hidden="true"><i /><i /><i /></span>{t("Tutor 正在思考下一步…")}</div> : null}
          {state.problemContext?.choices && state.allowedNextInputs.includes("submit_attempt") && <section ref={choices} aria-label={t("选择题诊断")} className={productClass("mt-card mt-rise p-5")}><h2 className="mb-3 text-base font-semibold">{t("选择题诊断")}</h2><p className="mb-4 break-words">{state.problemContext.display_text}</p>{state.problemContext.options_exposed && state.problemContext.response_mode === "free_response" ? <p className="mb-4 text-sm leading-6">{t("已查看选项，本题后续作答记为诊断。独立迁移需要再尝试一道未见新题。")}</p> : null}<ChoiceQuestion key={`${state.cycleId}:${state.problemContext.choices.version}`} choices={state.problemContext.choices} busy={busy || !connected} onSubmit={choice_id => send("submit_attempt", {choice_id, choice_version: state.problemContext?.choices?.version ?? ""})} /></section>}
          {state.messages.length > 0 ? <StudentNextStep context={state.problemContext} plan={state.teachingPlan} evidence={state.evidenceSummary} offer={state.activeOffer} actions={state.allowedActions} allowed={state.allowedNextInputs} busy={busy} disabled={!connected} onCommand={(command, payload) => send(command, payload)} onWrite={() => { if (state.problemContext?.choices) choices.current?.querySelector<HTMLInputElement>('input[type="radio"]:not(:disabled)')?.focus(); else { setAttemptBinding(currentAttemptBinding(state)); setComposeFocus(current => current + 1); } }} /> : null}
          {feedback && <WorkingSheet key={key+":"+feedback.revision} feedback={feedback} disabled={locked||!binding}
            onCheck={answer=>binding ? sendAttempt(answer,binding) : Promise.resolve(false)}
            onAsk={text=>send("send_message",{text})}/>}
          {discussion && <div className={styles.modes} aria-label={t("选择学习方式")}>
            <button type="button" disabled={locked||!studentActionEnabled("request_hint",state.allowedActions,state.allowedNextInputs)} aria-pressed={mode==="hint"} onClick={()=>send("request_hint")}><Lightbulb size={15}/>{t("只给提示")}</button>
            <button type="button" disabled={locked} aria-pressed={mode==="check"} onClick={()=>insert({text:"检查我的步骤\n"})}><PencilLine size={15}/>{t("检查步骤")}</button>
            {graph && <button type="button" disabled={locked} aria-pressed={!!visible && mode==="explore"} onClick={openBoard}><ChartSpline size={15}/>{t("画图探索")}</button>}
            <button type="button" disabled={locked||!studentActionEnabled("request_solution",state.allowedActions,state.allowedNextInputs)} aria-pressed={mode==="solution"} onClick={()=>send("request_solution")}><BookOpen size={15}/>{t("完整解答")}</button>
            {context?.diagnostic_probe && <button type="button" disabled={locked} onClick={()=>send("send_message",{text:"跳过"})}>{t("跳过追问")}</button>}
          </div>}
          {!discussion && <NearbyPractice problem={state.recoveryProblem} disabled={busy || !connected} onChoose={text => send("send_message", { text })} />}
        </div>
      </div>
      {scroll.away ? <button type="button" onClick={scroll.toLatest} className={productClass("mt-jump-latest")}><ArrowDown className="h-4 w-4" aria-hidden="true" />{t("回到最新")}</button> : null}
      </div>
      {referenceScope.blocking ? <p role="status" className="px-5 pt-2 text-xs leading-6 text-[var(--muted-foreground)]">{referenceScope.saving ? t("正在应用资料范围，请稍候再发送。") : t("资料范围尚待确认，请在对话资料中重新读取后继续。")}</p> : null}
      <ChatComposer insertRequest={insertRequest} networkSearch={networkSearch} onNetworkSearchChange={toggleNetwork} problemKey={`${state.cycleId}:${state.problemRevision}`} attemptMode={attemptMode} onExitAttempt={() => setAttemptBinding(null)} onSendAttempt={text => attemptBinding && !referenceScope.blocking ? sendAttempt(text, attemptBinding) : Promise.resolve(false)} focusRequest={composeFocus} placeholder={state.problemContext?.lifecycle.toUpperCase() === "ACTIVE" ? t("写下这一步，或告诉我哪里卡住了…") : undefined} onCancel={() => send("cancel_turn")} busy={busy} disabled={!connected} onSend={(text, attachments) => referenceScope.blocking ? Promise.resolve(false) : sendOnlineMessage(text, attachments)} onAddMaterial={() => { toolOpener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null; setTool("documents"); }} />
    </section>
    {tool ? <TutorToolsPanel view={tool} onClose={closeTool} sessionId={sessionId} referenceScope={referenceScope} level={state.assistanceLevel} plan={state.teachingPlan} discussion={state.problemContext?.lifecycle === "discussion"} evidence={state.evidenceSummary} diagnosis={state.diagnosis} offer={state.activeOffer} actions={state.allowedActions} allowed={state.allowedNextInputs} busy={busy} disabled={!connected} onCommand={(command, payload) => { if (!referenceScope.blocking) send(command, payload); }} /> : null}
  </div>;
}
