import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, BatteryFull, ChevronLeft, Radio, Send, Signal } from "lucide-react";
import { ImpactPanel } from "@/components/ImpactPanel";
import { AwsPipelineVisualizer, PIPELINE_STAGES, didRunStage } from "@/components/AwsPipelineVisualizer";
import { fetchTraces, isLiveAwsConfigured, sendWebhook, type LangMode, type TraceItem } from "@/lib/api";

const EXAMPLES = ["HELP", "उत्पन्नाचा दाखला कसा काढायचा", "hava thane", "ALERT RAJASTHAN", "CHECK Bank KYC pending, account blocked today. Click bit.ly/kyc-upd", "FRAUD", "ROJGAR MAHARASHTRA", "RATION PHH 4", "soyabean msp", "kal nashik mein baarish hogi kya", "Pension kaise milega?", "WAGLE PANI NAHI", "SAFE ADD 9876543210", "SOS"];
const LANGS: { id: LangMode; label: string }[] = [
  { id: "auto", label: "Auto" },
  { id: "mr-latn", label: "Marathi (Roman)" },
  { id: "hi-latn", label: "Hinglish" },
  { id: "en", label: "English" },
  { id: "mr-deva", label: "मराठी" },
];
// One id per browser tab, so SAFE contacts and follow-ups stay separate between visitors.
const SESSION_ID = Math.random().toString(36).slice(2, 14);
const SCHEME_TOPICS: Record<string, string> = { "ASK PM KISAN": "PM_KISAN", "ASK MAHADBT": "MAHADBT" };
const FOLLOWUPS = ["HOW MUCH", "HOW DO I APPLY", "HOW DO I DO EKYC", "SOURCE"];

type Message = { id: number; direction: "in" | "out"; text: string };
type Phase = "idle" | "typing" | "waiting" | "replay";

export default function App() {
  const reducedMotion = useReducedMotion();
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [topic, setTopic] = useState<string>();
  const [phase, setPhase] = useState<Phase>("idle");
  const [traceId, setTraceId] = useState<string>();
  const [trace, setTrace] = useState<TraceItem>();
  const [activeStage, setActiveStage] = useState(-1);
  const [error, setError] = useState("");
  const [rupeeTrap, setRupeeTrap] = useState(false);
  const [lang, setLang] = useState<LangMode>("auto");
  const messageId = useRef(0);
  const logRef = useRef<HTMLDivElement>(null);
  const busy = phase !== "idle";

  const traces = useQuery({
    queryKey: ["demo-traces", traceId],
    queryFn: () => fetchTraces(40),
    enabled: Boolean(traceId) && phase === "waiting",
    refetchInterval: traceId && phase === "waiting" ? 750 : false,
  });
  const matched = traces.data?.traces.find((item) => item.trace_id === traceId);

  useEffect(() => {
    if (!traceId || phase !== "waiting") return;
    const timeout = window.setTimeout(() => {
      setTraceId(undefined);
      setActiveStage(-1);
      setPhase("idle");
      setError("No reply arrived. Send another SMS to retry.");
    }, 20000);
    return () => window.clearTimeout(timeout);
  }, [traceId, phase]);

  useEffect(() => {
    if (!matched) return;
    setTrace(matched);
    setPhase("replay");
    const stages = PIPELINE_STAGES.flatMap((stage, index) => didRunStage(stage.id, matched) ? [index] : []);
    const interval = reducedMotion ? 0 : 290;
    const timers = stages.map((stage, index) => window.setTimeout(() => setActiveStage(stage), index * interval));
    timers.push(window.setTimeout(() => {
      const reply: Message = { id: ++messageId.current, direction: "in", text: matched.reply };
      setMessages((previous) => [...previous, reply]);
      setTraceId(undefined);
      setActiveStage(-1);
      setPhase("idle");
    }, stages.length * interval));
    return () => timers.forEach(window.clearTimeout);
  }, [matched, reducedMotion]);

  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [messages, phase]);

  async function send(text: string, typeIt = false, channel: "EMULATOR" | "MISSED_CALL" = "EMULATOR", trap = rupeeTrap) {
    const message = text.trim();
    if (!message || busy) return;
    setError("");
    setTrace(undefined);
    setActiveStage(-1);
    if (typeIt && !reducedMotion) {
      setPhase("typing");
      setDraft("");
      for (let index = 1; index <= message.length; index++) {
        await new Promise((resolve) => window.setTimeout(resolve, 25));
        setDraft(message.slice(0, index));
      }
      await new Promise((resolve) => window.setTimeout(resolve, 140));
    }

    const normalized = message.toUpperCase().replace(/[?.!]+$/, "").replace(/\s+/g, " ");
    // Free-text questions keep their original casing and script for the assistant.
    const command = topic && FOLLOWUPS.includes(normalized) ? `FOLLOWUP ${topic} ${normalized}` : message;
    if (!FOLLOWUPS.includes(normalized)) setTopic(SCHEME_TOPICS[normalized]);
    setDraft("");
    const outgoing: Message = { id: ++messageId.current, direction: "out", text: channel === "MISSED_CALL" ? "Simulated missed call" : message };
    setMessages((previous) => [...previous, outgoing]);
    setPhase("waiting");
    setActiveStage(0);
    try {
      const response = await sendWebhook({
        phone: "+910000000000",
        channel,
        text: command,
        lang,
        simulate_rupee_trap: trap,
        session: SESSION_ID,
      });
      setTraceId(response.trace_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send the SMS.");
      setActiveStage(-1);
      setPhase("idle");
    }
  }

  return (
    <div className="demo-page">
      <header className="demo-header">
        <div className="demo-brand"><span><Radio size={19} /></span>MissedCall Cloud</div>
        <span className="demo-environment"><i />{isLiveAwsConfigured ? "AWS connected" : "Local preview"}</span>
      </header>
      <main className="demo-workspace">
        <div className="demo-intro">
          <h1>Send a text.<br /> Watch it work.</h1>
          <p>Mandi prices, weather, government schemes and a safety alert, on any phone, with no internet. Try it here, or text or give a missed call to the number on screen from a real phone.</p>
        </div>
        <div className="demo-stage">
          <section className="phone-station" aria-label="Virtual SMS phone">
            <div className="phone-shell">
              <div className="phone-screen">
                <div className="phone-status"><span>SMS</span><div className="phone-camera" /><span><Signal size={15} /><BatteryFull size={17} /></span></div>
                <div className="phone-contact">
                  <button type="button" title="Restart conversation" aria-label="Restart conversation" disabled={busy} onClick={() => { setMessages([]); setTopic(undefined); setTrace(undefined); setDraft(""); setError(""); }}><ChevronLeft size={20} /></button>
                  <div><strong>MissedCall Cloud</strong><small>Text messages</small></div>
                </div>
                <div className="phone-log" role="log" aria-label="SMS conversation" ref={logRef}>
                  {messages.length === 0 && <p className="phone-empty">Send a message to start.<br />Try <strong>KANDA LASALGAON</strong> or <strong>SOS</strong> below.</p>}
                  <AnimatePresence initial={false}>
                    {messages.map((message) => (
                      <motion.div key={message.id} className={`sms-bubble sms-${message.direction}`}
                        initial={reducedMotion ? false : { opacity: 0, y: 10, scale: 0.95 }}
                        animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ duration: 0.24 }}>
                        {message.text}
                      </motion.div>
                    ))}
                  </AnimatePresence>
                  {(phase === "waiting" || phase === "replay") && <div className="sms-bubble sms-in sms-waiting" role="status" aria-label="Waiting for SMS reply"><i /><i /><i /></div>}
                </div>
                <form className="phone-compose" onSubmit={(event) => { event.preventDefault(); void send(draft); }}>
                  <input aria-label="Text message" placeholder="Text message" value={draft} onChange={(event) => setDraft(event.target.value)} disabled={busy} maxLength={160} />
                  <button type="submit" aria-label="Send SMS" disabled={busy || !draft.trim()}><Send size={17} /></button>
                </form>
                <div className="phone-home" />
              </div>
            </div>
            <div className="phone-shortcuts" aria-label="Example text messages">
              {(topic ? ["HOW MUCH?", "HOW DO I APPLY?", ...EXAMPLES] : EXAMPLES).map((example) => (
                <button key={example} type="button" onClick={() => void send(example, true)} disabled={busy}>{example}</button>
              ))}
              <button type="button" disabled={busy} onClick={() => void send("KANDA LASALGAON", false, "MISSED_CALL", false)}>Simulate missed call</button>
              <label>Reply language{" "}
                <select value={lang} onChange={(event) => setLang(event.target.value as LangMode)} disabled={busy}>
                  {LANGS.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
                </select>
              </label>
              <label><input type="checkbox" checked={rupeeTrap} onChange={(event) => setRupeeTrap(event.target.checked)} disabled={busy} /> Test ₹ encoding</label>
            </div>
            {error && <p className="phone-error" role="alert">{error}</p>}
          </section>
          <AwsPipelineVisualizer activeStage={activeStage} trace={trace} waiting={phase === "waiting"} />
        </div>
        <ImpactPanel />
        <footer className="demo-footer">
          <span>Techfest IIT Bombay · Campus to Cloud</span>
          <a href="https://www.pmkisan.gov.in/" target="_blank" rel="noreferrer">Official PM-KISAN source <ArrowUpRight size={15} /></a>
        </footer>
      </main>
    </div>
  );
}
