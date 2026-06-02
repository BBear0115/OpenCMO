import { useEffect, useRef, useState } from "react";
import { Bot, Boxes, Building2, ChevronDown, Mic, MicOff, Paperclip, Send, Wand2, X } from "lucide-react";
import { structureVoiceTranscript } from "../../api/chat";
import { useI18n } from "../../i18n";
import type { Project } from "../../types";

type SpeechRecognitionEventLike = Event & {
  resultIndex: number;
  results: ArrayLike<{
    isFinal: boolean;
    0: { transcript: string };
  }>;
};

type SpeechRecognitionErrorEventLike = Event & {
  error?: string;
};

type SpeechRecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike;

declare global {
  interface Window {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  }
}

function normalizeSpeechLocale(locale: string) {
  if (locale.startsWith("zh")) return "zh-CN";
  if (locale.startsWith("es")) return "es-ES";
  return "en-US";
}

export function ChatInput({
  onSend,
  disabled,
  currentExpertLabel,
  brandSpaceLabel,
  brandSpaces = [],
  selectedBrandSpaceId,
  onBrandSpaceChange,
  draftValue,
  onDraftApplied,
}: {
  onSend: (content: string) => void;
  disabled: boolean;
  currentExpertLabel?: string;
  brandSpaceLabel?: string | null;
  brandSpaces?: Project[];
  selectedBrandSpaceId?: number | null;
  onBrandSpaceChange?: (projectId: number) => void;
  draftValue?: string;
  onDraftApplied?: () => void;
}) {
  const [value, setValue] = useState("");
  const [voiceState, setVoiceState] = useState<"idle" | "recording" | "structuring" | "done" | "error">("idle");
  const [voiceStatus, setVoiceStatus] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const finalTranscriptRef = useRef("");
  const interimTranscriptRef = useRef("");
  const manualStopRef = useRef(false);
  const { t, locale } = useI18n();

  useEffect(() => {
    const draft = window.sessionStorage.getItem("opencmo_chat_draft");
    if (!draft) return;
    window.sessionStorage.removeItem("opencmo_chat_draft");
    setInputValue(draft);
  }, []);

  useEffect(() => {
    if (!draftValue) return;
    setInputValue(draftValue);
    onDraftApplied?.();
  }, [draftValue, onDraftApplied]);

  const resizeTextarea = () => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`;
    }
  };

  const setInputValue = (nextValue: string) => {
    setValue(nextValue);
    window.requestAnimationFrame(resizeTextarea);
  };

  const handleSubmit = () => {
    if (!value.trim() || disabled || voiceState === "recording" || voiceState === "structuring") return;
    onSend(value);
    setValue("");
    setVoiceState("idle");
    setVoiceStatus("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleInput = () => {
    resizeTextarea();
  };

  const applyTranscript = () => {
    const transcript = `${finalTranscriptRef.current} ${interimTranscriptRef.current}`.trim();
    setInputValue(transcript);
  };

  const finishVoiceInput = async () => {
    const transcript = `${finalTranscriptRef.current} ${interimTranscriptRef.current}`.trim();
    interimTranscriptRef.current = "";
    if (!transcript) {
      setVoiceState("error");
      setVoiceStatus(t("chat.voiceNoSpeech"));
      return;
    }
    setVoiceState("structuring");
    setVoiceStatus(t("chat.voiceStructuring"));
    try {
      const result = await structureVoiceTranscript(transcript, locale);
      setInputValue(result.structured_text || transcript);
      setVoiceState("done");
      setVoiceStatus(result.fallback ? t("chat.voiceDoneFallback") : t("chat.voiceDone"));
    } catch {
      setInputValue(transcript);
      setVoiceState("error");
      setVoiceStatus(t("chat.voiceStructureFailed"));
    }
  };

  const stopVoiceInput = () => {
    if (!recognitionRef.current) return;
    manualStopRef.current = true;
    recognitionRef.current.stop();
    setVoiceStatus(t("chat.voiceStructuring"));
  };

  const cancelVoiceInput = () => {
    manualStopRef.current = false;
    recognitionRef.current?.abort();
    recognitionRef.current = null;
    finalTranscriptRef.current = "";
    interimTranscriptRef.current = "";
    setInputValue("");
    setVoiceState("idle");
    setVoiceStatus("");
  };

  const startVoiceInput = () => {
    if (disabled || voiceState === "structuring") return;
    const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!Recognition) {
      setVoiceState("error");
      setVoiceStatus(t("chat.voiceUnsupported"));
      return;
    }

    finalTranscriptRef.current = "";
    interimTranscriptRef.current = "";
    manualStopRef.current = false;
    const recognition = new Recognition();
    recognitionRef.current = recognition;
    recognition.lang = normalizeSpeechLocale(locale);
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        const alternative = result?.[0];
        if (!result || !alternative) continue;
        const chunk = alternative.transcript;
        if (result.isFinal) {
          finalTranscriptRef.current = `${finalTranscriptRef.current} ${chunk}`.trim();
        } else {
          interim += chunk;
        }
      }
      interimTranscriptRef.current = interim.trim();
      applyTranscript();
      setVoiceStatus(t("chat.voiceTranscribing"));
    };
    recognition.onerror = (event) => {
      setVoiceState("error");
      setVoiceStatus(event.error === "not-allowed" ? t("chat.voicePermissionDenied") : t("chat.voiceFailed"));
    };
    recognition.onend = () => {
      recognitionRef.current = null;
      if (manualStopRef.current) {
        void finishVoiceInput();
      } else if (voiceState === "recording") {
        setVoiceState("idle");
        setVoiceStatus("");
      }
    };

    try {
      recognition.start();
      setVoiceState("recording");
      setVoiceStatus(t("chat.voiceRecording"));
      setInputValue("");
    } catch {
      setVoiceState("error");
      setVoiceStatus(t("chat.voiceFailed"));
    }
  };

  const voiceBusy = voiceState === "recording" || voiceState === "structuring";
  const expertLabel = currentExpertLabel || t("chat.defaultExpert");
  const brandLabel = brandSpaceLabel || t("chat.allProjects");

  return (
    <div className="mt-4 rounded-[1.5rem] bg-slate-50 p-1 ring-1 ring-slate-200/60 transition-shadow focus-within:ring-slate-300 focus-within:shadow-sm">
      {voiceStatus && (
        <div className="flex items-center justify-between gap-3 border-b border-slate-200/70 px-3 py-2 text-xs text-slate-500">
          <span className={voiceState === "error" ? "text-rose-600" : voiceState === "recording" ? "text-indigo-600" : "text-slate-500"}>
            {voiceStatus}
          </span>
          {voiceState === "recording" && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={cancelVoiceInput}
                className="inline-flex h-7 items-center gap-1 rounded-lg px-2 font-semibold text-slate-500 hover:bg-white hover:text-slate-800"
              >
                <X size={13} />
                {t("common.cancel")}
              </button>
              <button
                type="button"
                onClick={stopVoiceInput}
                className="inline-flex h-7 items-center gap-1 rounded-lg bg-slate-900 px-2 font-semibold text-white hover:bg-slate-800"
              >
                <Wand2 size={13} />
                {t("chat.voiceFinish")}
              </button>
            </div>
          )}
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/70 px-3 py-2 text-xs text-slate-500">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          <div className="inline-flex h-7 max-w-[150px] items-center gap-1.5 rounded-lg px-2 font-semibold text-slate-600">
            <Bot size={13} />
            <span className="truncate">{expertLabel}</span>
          </div>
          <button type="button" className="inline-flex h-7 items-center gap-1.5 rounded-lg px-2 font-semibold text-slate-500 hover:bg-white hover:text-slate-900">
            <span>{t("chat.defaultModel")}</span>
            <ChevronDown size={12} />
          </button>
          <button type="button" className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-slate-500 hover:bg-white hover:text-slate-900" aria-label={t("chat.attach")}>
            <Paperclip size={14} />
          </button>
          <button type="button" className="inline-flex h-7 items-center gap-1.5 rounded-lg px-2 font-semibold text-slate-500 hover:bg-white hover:text-slate-900">
            <Boxes size={13} />
            <span>{t("chat.skillsEntry")}</span>
          </button>
        </div>
        <div className="group relative">
          <button type="button" className="inline-flex h-7 max-w-[180px] items-center gap-1.5 rounded-lg px-2 font-semibold text-slate-600 hover:bg-white hover:text-slate-900">
            <Building2 size={13} />
            <span className="truncate">{brandLabel}</span>
            <ChevronDown size={12} />
          </button>
          {brandSpaces.length > 0 && onBrandSpaceChange ? (
            <div className="invisible absolute right-0 top-full z-20 mt-1 w-56 rounded-lg border border-slate-200 bg-white p-1 opacity-0 shadow-lg transition group-hover:visible group-hover:opacity-100 group-focus-within:visible group-focus-within:opacity-100">
              {brandSpaces.map((project) => (
                <button
                  key={project.id}
                  type="button"
                  onClick={() => onBrandSpaceChange(project.id)}
                  className={`flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-2 text-left text-xs font-medium ${
                    selectedBrandSpaceId === project.id ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <span className="truncate">{project.brand_name}</span>
                </button>
              ))}
            </div>
          ) : null}
        </div>
      </div>
      <div className="flex items-end">
        <textarea
          ref={textareaRef}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          onInput={handleInput}
          disabled={disabled || voiceState === "structuring"}
          placeholder={voiceState === "recording" ? t("chat.voiceListening") : t("chat.placeholder")}
          rows={1}
          className="max-h-48 flex-1 resize-none bg-transparent px-4 py-3 text-[15px] text-slate-800 placeholder:text-slate-400 focus:outline-none disabled:opacity-50"
        />
        <button
          type="button"
          onClick={voiceState === "recording" ? stopVoiceInput : startVoiceInput}
          disabled={disabled || voiceState === "structuring"}
          className={`mb-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-full transition-transform hover:scale-105 active:scale-95 disabled:opacity-40 disabled:hover:scale-100 ${
            voiceState === "recording"
              ? "bg-indigo-600 text-white shadow-sm"
              : "text-slate-500 hover:bg-white hover:text-slate-900"
          }`}
          aria-label={voiceState === "recording" ? t("chat.voiceFinish") : t("chat.voiceStart")}
        >
          {voiceState === "recording" ? <MicOff size={16} /> : <Mic size={16} />}
        </button>
        <button
          type="button"
          onClick={handleSubmit}
          disabled={disabled || voiceBusy || !value.trim()}
          className="mb-1 mr-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-900 text-white shadow-sm transition-transform hover:scale-105 active:scale-95 disabled:opacity-40 disabled:hover:scale-100"
        >
          <Send size={16} className="-ml-0.5" />
        </button>
      </div>
    </div>
  );
}
