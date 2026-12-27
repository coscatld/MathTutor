"use client";

import { productClass } from "@/styles/product-classes";
import {useI18n} from "@/lib/i18n";
import { ArrowUp, Globe2, ImagePlus, Loader2, Paperclip, Sigma } from "lucide-react";
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { useUnsavedNavigation } from "../hooks/useUnsavedNavigation";
import { useChatAttachments } from "../hooks/useChatAttachments";
import { deliverDraft, type ChatAttachment } from "../lib/attachments";
import { useToast } from "../desktop/components/ToastProvider";
import dynamic from "next/dynamic";
import { formulaKeys, formulaRange, insertFormula, rootChoices } from "../lib/formula-input";
import ImageAttachments from "./ImageAttachments";
import SlashSuggestions from "./SlashSuggestions";
import {usePluginCommands} from "../hooks/usePluginCommands";
import {availableCommands, isSlashCommand, slashQuery} from "../lib/plugin-commands";
import type {PluginCommand} from "../community/api";
const FormulaField = dynamic(() => import("./FormulaField"), {ssr:false});
const Transcription = dynamic(() => import("./Transcription"), {ssr:false});

export default function ChatComposer({ insertRequest, busy, disabled, onSend, onSendAttempt, networkSearch = false, onNetworkSearchChange, attemptMode = false, problemKey = "", onExitAttempt, onAddMaterial, onCancel, focusRequest = 0, placeholder = "输入问题，或粘贴截图…" }: { insertRequest?: {text:string}; busy: boolean; disabled: boolean; onSend: (text: string, attachments: ChatAttachment[]) => Promise<boolean>; onSendAttempt?: (text: string) => Promise<boolean>; networkSearch?: boolean; onNetworkSearchChange?: (enabled: boolean) => void; attemptMode?: boolean; problemKey?: string; onExitAttempt?: () => void; onAddMaterial: () => void; onCancel?: () => void; focusRequest?: number; placeholder?: string }) {
  const {t} = useI18n();
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [failed, setFailed] = useState(false);
  const inFlight = useRef(false);
  const picker = useRef<HTMLInputElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { if (focusRequest > 0) input.current?.focus(); }, [focusRequest]);
  useLayoutEffect(() => {
    const node = input.current;
    if (!node) return;
    const resize = () => { node.style.height = "0px"; node.style.height = `${node.scrollHeight}px`; };
    resize();
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width;
      if (width !== lastWidth) { lastWidth = width; resize(); }
    });
    let lastWidth = node.getBoundingClientRect().width;
    observer.observe(node);
    return () => observer.disconnect();
  }, [text]);
  const images = useChatAttachments();
  const [formulasOpen, setFormulasOpen] = useState(false);
  const formulasId = useId();
  const cursorAfterInsert = useRef<number | null>(null);
  useLayoutEffect(() => {
    if (cursorAfterInsert.current === null || !input.current) return;
    input.current.focus();
    input.current.setSelectionRange(cursorAfterInsert.current, cursorAfterInsert.current);
    cursorAfterInsert.current = null;
  });
  const [formula, editFormula] = useState<ReturnType<typeof formulaRange>|null>(null);
  const [transcribe, setTranscribe] = useState<ChatAttachment|null>(null);
  const [roles, setRoles] = useState<Record<string,string>>({});
  const [consent, setConsent] = useState("");
  const upload = images.attachments.filter(a=>roles[a.id] && roles[a.id] !== "private");
  const consentKey = upload.map(a=>a.id+roles[a.id]).join(",");
  const ambiguous = rootChoices(text);
  const replace = (start:number, end:number, value:string, cursor=start+value.length) => {
    const node = input.current;
    if (!node) return;
    node.focus();
    node.setSelectionRange(start,end);
    // The browser edit path keeps native undo/redo for mixed IME and math input.
    if (!document.execCommand?.("insertText", false, value)) {
      setText(node.value.slice(0,start) + value + node.value.slice(end));
      cursorAfterInsert.current = cursor;
    }
    node.setSelectionRange(cursor,cursor);
  };
  const consumed = useRef<typeof insertRequest>(undefined);
  useEffect(()=>{
    if (!insertRequest || consumed.current === insertRequest || !input.current || formula) return;
    consumed.current = insertRequest;
    const {selectionStart,selectionEnd} = input.current;
    replace(selectionStart,selectionEnd,insertRequest.text);
  },[insertRequest,formula]);
  const addFormula = (token:typeof formulaKeys[number]["insert"]) => {
    if (!input.current) return;
    const {selectionStart:start,selectionEnd:end} = input.current;
    const next = insertFormula(text,start,end,token);
    replace(start,end,next.text.slice(start,next.text.length-(text.length-end)),next.cursor);
  };
  const [draftProblem, setDraftProblem] = useState<string | null>(null);
  useEffect(() => {
    if (!text.trim() && !images.attachments.length) setDraftProblem(null);
    else if (attemptMode && draftProblem === null) setDraftProblem(problemKey);
  }, [text, images.attachments.length, attemptMode, draftProblem, problemKey]);
  const staleAttempt = draftProblem !== null && draftProblem !== problemKey;
  const discard = () => { setText(""); setRoles({}); setConsent(""); editFormula(null); images.clearAttachments(); setDraftProblem(null); };
  const draftVersion = JSON.stringify([text, images.attachments.map(attachment => attachment.id), draftProblem, problemKey, attemptMode]);
  useUnsavedNavigation(text.trim() || images.attachments.length ? t("有未发送的文字或图片，离开将丢弃这份草稿。") : "", discard, draftVersion);
  const exitAttempt = () => { setDraftProblem(null); onExitAttempt?.(); };
  const toast = useToast();
  const locked = busy || sending || disabled;
  const commandDraft = isSlashCommand(text.trim());
  const stepDraft = attemptMode && !commandDraft;
  const imageDraft = images.attachments.length > 0;
  const readyToSend = !formula && (attemptMode || !upload.length || consent === consentKey) && Boolean(text.trim() || (!attemptMode && upload.length)) && !(attemptMode && commandDraft && imageDraft);
  const query = slashQuery(text), [dismissed, setDismissed] = useState(false), [selected, setSelected] = useState(0), [composing, setComposing] = useState(false), listId = useId();
  const menu = query !== null && !dismissed && !locked && !composing;
  const commands = usePluginCommands(menu), candidates = availableCommands(commands.items, query || "");
  useEffect(() => {setSelected(0);}, [query]);
  const chosen = Math.min(selected, Math.max(0, candidates.length - 1));
  const choose = (command: PluginCommand) => {setText(`/${command.command} `); setDismissed(true); input.current?.focus();};
  const submit = async () => {
    if (!readyToSend || locked || composing || staleAttempt || inFlight.current) return;
    inFlight.current = true; setSending(true); setFailed(false);
    try {
      const sendDraft = stepDraft ? (draft: string) => onSendAttempt?.(draft) ?? Promise.resolve(false) : onSend;
      const prompt = !stepDraft && upload.length ? upload.map((a,i)=>t("图")+(i+1)+" · "+t(roles[a.id] === "work" ? "作答" : "题图")).join("，")+"\n"+text : text;
      const sent = stepDraft ? [] : upload;
      const clearSent = () => {
        setText(""); setConsent(""); setDraftProblem(null);
        for (const image of sent) images.removeAttachment(image.id);
        // Images that were not transmitted stay private for the next line.
        setRoles({});
      };
      if (!await deliverDraft(prompt, sent, sendDraft, clearSent, stepDraft)) {
        setFailed(true); toast({ title: "发送未完成，文字和图片已保留，可点击重试。", tone: "error" });
      }
    } catch (error) { setFailed(true); toast({ title: error instanceof Error ? error.message : "发送失败，请重试。", tone: "error" }); }
    finally { inFlight.current = false; setSending(false); }
  };
  return <div className={productClass("mt-composer")}>
    {staleAttempt ? <p role="alert" className="mt-note mt-note-warning p-3 text-sm">{t("这是旧题草稿，题目已变化，不能提交到当前题目。")}<button type="button" onClick={exitAttempt} className={productClass("mt-btn")}>{t("保留文字并改为提问")}</button><button type="button" onClick={discard} className={productClass("mt-btn")}>{t("丢弃旧题草稿")}</button></p> : null}
    {attemptMode ? <div className={productClass("mt-composer-mode")} role="status"><span>{imageDraft ? t("草稿图仅供对照，输入的文字步骤将由本机核验。") : commandDraft ? t("本条将调用插件，不记为本题作答") : t("逐行写步骤 · Ctrl / ⌘ + Enter 提交")}</span><button type="button" disabled={locked} onClick={exitAttempt}>{imageDraft ? t("改为图片提问") : t("改为提问")}</button></div> : null}
    <div onDragEnter={locked ? undefined : images.onDragEnter} onDragLeave={images.onDragLeave} onDragOver={e => { if (e.dataTransfer.types.includes("Files")) e.preventDefault(); }} onDrop={e => { if (locked) e.preventDefault(); else images.handleDrop(e); }} className={productClass(`mt-composer-box relative ${images.dragging ? "ring-2 ring-[var(--ring)]" : ""}`)}>
      {images.dragging && <div className={productClass("pointer-events-none absolute inset-0 z-10 flex items-center justify-center rounded-[24px] bg-[var(--primary-soft)] text-sm text-[var(--primary-text)]")}>{t("松开以上传图片")}</div>}
      <ImageAttachments images={images.attachments.map(a => ({ id: a.id, name: a.name, url: a.previewUrl }))} onRemove={images.removeAttachment} disabled={locked} />
      {imageDraft && <div className="max-h-[18dvh] overflow-y-auto px-2 pb-2 text-xs">
        {images.attachments.map((a,i)=><div className="flex flex-wrap items-center gap-2" key={a.id}>
          <span className="max-w-32 truncate">{i+1} · {a.name}</span>
          {!attemptMode && <select className="rounded-lg bg-[var(--muted)] p-1.5" disabled={locked} aria-label={t("图片用途")} value={roles[a.id]||"private"} onChange={e=>{setRoles({...roles,[a.id]:e.target.value});setConsent("");}}>
            <option value="private">{t("草稿 · 仅自己可见")}</option><option value="problem">{t("题图")}</option><option value="work">{t("作答")}</option>
          </select>}
          <button type="button" disabled={locked || !!formula} className="rounded-lg p-2 text-[var(--primary-text)] hover:bg-[var(--accent)]" onClick={()=>setTranscribe(a)}>{t("裁剪与转写")}</button>
        </div>)}
        {!attemptMode && upload.length>0 && <label><input type="checkbox" checked={consent===consentKey} onChange={e=>setConsent(e.target.checked?consentKey:"")}/> {t("允许把选中的原图发送给当前模型，可能使用云服务")}</label>}
      </div>}
      {transcribe && <Transcription image={transcribe} onClose={()=>setTranscribe(null)} onApply={value=>{
        setRoles({...roles,[transcribe.id]:"private"}); setConsent(""); setTranscribe(null);
        const node=input.current!;
        replace(node.selectionStart,node.selectionEnd,value);
      }}/>}
      {menu ? <SlashSuggestions id={listId} items={candidates} selected={chosen} loading={commands.loading} error={commands.error} choose={choose} select={setSelected} retry={() => void commands.refresh()} /> : null}
      <textarea ref={input} value={text} onChange={event => {setText(event.target.value); setDismissed(false);}} onPaste={images.handlePaste} onCompositionStart={() => setComposing(true)} onCompositionEnd={() => setComposing(false)} onFocus={() => {if (menu) void commands.refresh();}} onKeyDown={event => {
        if (event.nativeEvent.isComposing || composing || event.keyCode === 229) return;
        if (event.key==="Tab" && !event.shiftKey) {
          const node=event.currentTarget, offset=node.selectionEnd;
          const gap=text.slice(offset).search(/\(\)|\{\}/);
          if (gap>=0) {event.preventDefault(); node.setSelectionRange(offset+gap+1,offset+gap+1);return;}
        }
        if (menu && event.key === "Escape") {event.preventDefault(); setDismissed(true); return;}
        if (menu && candidates.length && (event.key === "ArrowDown" || event.key === "ArrowUp")) {event.preventDefault(); setSelected((chosen + (event.key === "ArrowDown" ? 1 : -1) + candidates.length) % candidates.length); return;}
        if (menu && candidates.length && event.key === "Enter" && !event.shiftKey) {event.preventDefault(); choose(candidates[chosen]); return;}
        if (event.key === "Enter" && !event.shiftKey && (!stepDraft || event.ctrlKey || event.metaKey)) {event.preventDefault(); void submit();}
      }} rows={1} readOnly={!!formula} disabled={locked} aria-label={t("聊天输入")} aria-describedby="composer-help" aria-autocomplete="list" aria-haspopup="listbox" aria-expanded={menu} aria-controls={menu ? listId : undefined} aria-activedescendant={menu && candidates.length ? `${listId}-${chosen}` : undefined} placeholder={attemptMode ? t("写本题的一步等式或答案，例如 2x=4…") : t(placeholder)} className={productClass("mt-composer-input")} />
      {ambiguous && !formula && !composing && <div className="flex items-center gap-2 px-2 text-xs">{t("根号包含哪一部分？")}{ambiguous.choices.map(choice=><button key={choice} type="button" disabled={locked} className="rounded-lg bg-[var(--primary-soft)] p-2" onClick={()=>replace(ambiguous.start,ambiguous.end,choice)}>{choice}</button>)}</div>}
      {formula && <FormulaField initial={formula.initial} onCancel={()=>editFormula(null)} onApply={latex=>{
        const node = input.current!;
        node.readOnly=false;
        replace(formula.start,formula.end,"$"+latex+"$"); editFormula(null); setFormulasOpen(false);
      }}/>}
      {formulasOpen && !formula && <div id={formulasId} role="group" aria-label={t("常用公式")} className="flex flex-wrap gap-1 border-t border-[var(--border)] py-1">
        <button type="button" className="rounded-xl bg-[var(--primary-soft)] px-3 text-sm text-[var(--primary-text)]" disabled={locked||composing}
          onClick={()=>{ const node=input.current!;editFormula(formulaRange(text,node.selectionStart,node.selectionEnd)); }}>{t("公式编辑")}</button>
        {formulaKeys.map(key => <button key={key.insert} type="button" disabled={locked || composing} title={t(key.label)} aria-label={t(key.label)} onClick={() => addFormula(key.insert)}
          className="min-h-11 min-w-11 rounded-md px-2 font-mono text-base hover:bg-[var(--accent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ring)]">{key.symbol}</button>)}
      </div>}
      <div className={productClass("flex flex-wrap items-center gap-1")}>
        <input ref={picker} type="file" accept="image/png,image/jpeg,image/webp" multiple hidden onChange={event => { images.addFiles(Array.from(event.target.files || [])); event.target.value = ""; }} />
        <button type="button" disabled={locked} onClick={() => picker.current?.click()} className={productClass("mt-icon-button p-2")} aria-label={t("上传图片")}><ImagePlus className="h-5 w-5" /></button>
        <button type="button" disabled={locked} onClick={() => setFormulasOpen(!formulasOpen)} aria-expanded={formulasOpen} aria-controls={formulasOpen ? formulasId : undefined} aria-label={t("常用公式")} title={t("常用公式")} className={productClass("mt-icon-button p-2")}><Sigma className="h-5 w-5" aria-hidden="true" /></button>
        <button type="button" onClick={onAddMaterial} className={productClass("mt-icon-button p-2")} aria-label={t("为当前对话添加资料")}><Paperclip className="h-5 w-5" /></button>
        {onNetworkSearchChange ? <button type="button" disabled={locked || attemptMode} onClick={() => onNetworkSearchChange(!networkSearch)} aria-pressed={networkSearch} title={t("按需搜索知乎公开资料")} className={`inline-flex min-h-11 items-center gap-1.5 rounded-full px-3 text-sm transition-colors ${networkSearch ? "bg-[var(--accent)] text-[var(--primary)]" : "text-[var(--muted-foreground)] hover:bg-[var(--accent)]"}`}><Globe2 className="h-4 w-4" aria-hidden="true" />{t("联网")}</button> : null}
        <span className={productClass("flex-1")} />
        {upload.length > 0 && !attemptMode && <span className="text-[11px] text-[var(--muted-foreground)]">{upload.length}{t("/4 · 发送时交给当前模型")}</span>}
        {busy && onCancel && <button type="button" onClick={onCancel} className="min-h-9 rounded-full px-3 text-sm text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]">{t("停止生成")}</button>}
        <button type="button" onClick={() => void submit()} disabled={!readyToSend || locked || staleAttempt} className={productClass("mt-send-button")} aria-label={failed ? t("重试发送") : attemptMode && !commandDraft ? t("提交本题步骤") : t("发送")}>{sending || busy ? <Loader2 className="h-4 w-4 animate-spin" /> : failed ? t("重试") : <ArrowUp className="h-[18px] w-[18px]" strokeWidth={2.25} />}</button>
      </div>
    </div>
    <p id="composer-help" className="sr-only">{attemptMode && !commandDraft ? <><kbd>Ctrl / ⌘ + Enter</kbd>{t("提交步骤 ·")} <kbd>Enter</kbd>{t("换行")}</> : <><kbd>Enter</kbd>{t("发送 ·")}<kbd>Shift</kbd> + <kbd>Enter</kbd>{t("换行 · 粘贴 / 拖入图片，每张最多 10 MB")}</>}</p>
  </div>;
}
