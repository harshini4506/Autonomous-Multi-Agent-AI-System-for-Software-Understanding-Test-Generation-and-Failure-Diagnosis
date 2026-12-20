import React, { useState, useEffect } from "react";
import { SettingsData } from "../types/api";
import { api } from "../services/api";
import {
  Settings as SettingsIcon, Cpu, Key, ShieldCheck,
  CheckCircle2, AlertTriangle, RefreshCw, Radio
} from "lucide-react";

export const SettingsPage: React.FC = () => {
  const [settings, setSettings] = useState<SettingsData | null>(null);
  const [llmProvider, setLlmProvider] = useState("mock");
  const [openAiKey, setOpenAiKey] = useState("");
  const [openAiModel, setOpenAiModel] = useState("gpt-4o");
  const [anthropicKey, setAnthropicKey] = useState("");
  const [anthropicModel, setAnthropicModel] = useState("claude-3-5-sonnet-20241022");
  const [ollamaUrl, setOllamaUrl] = useState("http://localhost:11434");
  const [ollamaModel, setOllamaModel] = useState("codellama");
  const [customApiBase, setCustomApiBase] = useState("");
  const [customApiKey, setCustomApiKey] = useState("");
  const [customModel, setCustomModel] = useState("");
  const [timeoutSec, setTimeoutSec] = useState(60);
  const [maxRepairs, setMaxRepairs] = useState(3);
  const [loading, setLoading] = useState(false);
  const [connStatus, setConnStatus] = useState<any>(null);
  const [savedSuccess, setSavedSuccess] = useState(false);

  useEffect(() => {
    loadSettings();
  }, []);

  const loadSettings = async () => {
    try {
      const data = await api.getSettings();
      setSettings(data);
      setLlmProvider(data.llm_provider);
      setOpenAiModel(data.openai_model);
      setAnthropicModel(data.anthropic_model);
      setOllamaUrl(data.ollama_base_url);
      setOllamaModel(data.ollama_model);
      setCustomApiBase(data.custom_api_base);
      setCustomModel(data.custom_model);
      setTimeoutSec(data.test_timeout_seconds);
      setMaxRepairs(data.max_repair_iterations);
    } catch (err) {
      console.error(err);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setSavedSuccess(false);
    try {
      const updated = await api.updateSettings({
        llm_provider: llmProvider,
        openai_api_key: openAiKey || undefined,
        openai_model: openAiModel,
        anthropic_api_key: anthropicKey || undefined,
        anthropic_model: anthropicModel,
        ollama_base_url: ollamaUrl,
        ollama_model: ollamaModel,
        custom_api_base: customApiBase,
        custom_api_key: customApiKey || undefined,
        custom_model: customModel,
        test_timeout_seconds: timeoutSec,
        max_repair_iterations: maxRepairs,
      });
      setSettings(updated);
      setCustomApiKey("");
      setSavedSuccess(true);
      setTimeout(() => setSavedSuccess(false), 3000);
    } catch (err: any) {
      alert(`Failed to save settings: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleTestConnection = async () => {
    setLoading(true);
    setConnStatus(null);
    try {
      const res = await api.testLlmConnection();
      setConnStatus(res);
    } catch (err: any) {
      setConnStatus({ status: "error", error: err.message });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-xl font-bold text-white tracking-tight">System & AI Agent Settings</h2>
        <p className="text-xs text-slate-400 mt-0.5">
          Configure provider-independent LLM adapters, execution sandboxing timeouts, and model parameters.
        </p>
      </div>

      <form onSubmit={handleSave} className="space-y-6">
        {/* LLM Provider Card */}
        <div className="rounded-xl border border-border bg-surface p-5 space-y-4">
          <div className="flex items-center justify-between pb-3 border-b border-border">
            <div className="flex items-center gap-2">
              <Cpu className="w-4 h-4 text-primary-400" />
              <h3 className="text-sm font-bold text-slate-200">LLM Provider Selection</h3>
            </div>
            <button
              type="button"
              onClick={handleTestConnection}
              disabled={loading}
              className="px-3 py-1.5 rounded-lg border border-border hover:bg-surface-raised text-xs text-primary-300 font-medium transition-colors"
            >
              Test Connectivity
            </button>
          </div>

          {connStatus && (
            <div className={`p-3 rounded-lg border text-xs font-mono ${
              connStatus.status === "connected"
                ? "bg-emerald-950/40 border-emerald-500/30 text-emerald-300"
                : "bg-rose-950/40 border-rose-500/30 text-rose-300"
            }`}>
              {connStatus.status === "connected" ? (
                <div>
                  <span className="font-bold flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4" /> Provider Connected ({connStatus.provider})
                  </span>
                  <p className="mt-1 text-[11px] text-slate-300">Model: {connStatus.model}</p>
                </div>
              ) : (
                <div>
                  <span className="font-bold flex items-center gap-1.5">
                    <AlertTriangle className="w-4 h-4" /> Connection Check Failed
                  </span>
                  <p className="mt-1 text-[11px]">{connStatus.error}</p>
                </div>
              )}
            </div>
          )}

          {/* Provider Radios */}
          <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            {[
              { id: "mock", label: "Deterministic Research Mode", desc: "Zero API Key Required (Offline)" },
              { id: "openai", label: "OpenAI GPT-4o", desc: "Cloud API" },
              { id: "anthropic", label: "Anthropic Claude 3.5", desc: "Cloud API" },
              { id: "ollama", label: "Ollama Local LLM", desc: "Localhost HTTP" },
              { id: "custom", label: "Custom OpenAI-Compatible", desc: "Custom endpoint" },
            ].map((p) => (
              <label
                key={p.id}
                className={`p-3.5 rounded-lg border cursor-pointer transition-all flex flex-col justify-between ${
                  llmProvider === p.id
                    ? "bg-primary-500/10 border-primary-500 text-white shadow-sm"
                    : "bg-[#05080f] border-border text-slate-400 hover:border-slate-600"
                }`}
              >
                <div>
                  <input
                    type="radio"
                    name="provider"
                    value={p.id}
                    checked={llmProvider === p.id}
                    onChange={(e) => setLlmProvider(e.target.value)}
                    className="sr-only"
                  />
                  <div className="text-xs font-bold">{p.label}</div>
                  <p className="text-[11px] text-slate-500 mt-1">{p.desc}</p>
                </div>
              </label>
            ))}
          </div>

          {/* Provider Specific Inputs */}
          {llmProvider === "openai" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">OpenAI API Key</label>
                <input
                  type="password"
                  value={openAiKey}
                  onChange={(e) => setOpenAiKey(e.target.value)}
                  placeholder={settings?.has_openai_key ? "••••••••••••••••••••••••" : "sk-..."}
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Model Name</label>
                <input
                  type="text"
                  value={openAiModel}
                  onChange={(e) => setOpenAiModel(e.target.value)}
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
                />
              </div>
            </div>
          )}

          {llmProvider === "anthropic" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Anthropic API Key</label>
                <input
                  type="password"
                  value={anthropicKey}
                  onChange={(e) => setAnthropicKey(e.target.value)}
                  placeholder={settings?.has_anthropic_key ? "••••••••••••••••••••••••" : "sk-ant-..."}
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Model Name</label>
                <input
                  type="text"
                  value={anthropicModel}
                  onChange={(e) => setAnthropicModel(e.target.value)}
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
                />
              </div>
            </div>
          )}

          {llmProvider === "ollama" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Ollama Base URL</label>
                <input
                  type="text"
                  value={ollamaUrl}
                  onChange={(e) => setOllamaUrl(e.target.value)}
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Model Tag</label>
                <input
                  type="text"
                  value={ollamaModel}
                  onChange={(e) => setOllamaModel(e.target.value)}
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
                />
              </div>
            </div>
          )}

          {llmProvider === "custom" && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">API Base URL</label>
                <input
                  type="url"
                  value={customApiBase}
                  onChange={(e) => setCustomApiBase(e.target.value)}
                  placeholder="https://provider.example/v1"
                  required
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">API Key (optional)</label>
                <input
                  type="password"
                  autoComplete="new-password"
                  value={customApiKey}
                  onChange={(e) => setCustomApiKey(e.target.value)}
                  placeholder={settings?.has_custom_key ? "••••••••••••••••••••••••" : "Provider API key"}
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
                />
                <p className="text-[11px] text-slate-500 mt-1">Leave blank to keep the saved key.</p>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Model Name</label>
                <input
                  type="text"
                  value={customModel}
                  onChange={(e) => setCustomModel(e.target.value)}
                  placeholder="Model identifier"
                  required
                  className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
                />
              </div>
            </div>
          )}
        </div>

        {/* Sandboxing & Execution Controls */}
        <div className="rounded-xl border border-border bg-surface p-5 space-y-4">
          <div className="flex items-center gap-2 pb-3 border-b border-border">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            <h3 className="text-sm font-bold text-slate-200">Execution Sandbox & Limits</h3>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Subprocess Test Timeout (seconds)
              </label>
              <input
                type="number"
                min="10"
                max="300"
                value={timeoutSec}
                onChange={(e) => setTimeoutSec(Number(e.target.value))}
                className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Max Self-Healing Iteration Retry Limit
              </label>
              <input
                type="number"
                min="1"
                max="10"
                value={maxRepairs}
                onChange={(e) => setMaxRepairs(Number(e.target.value))}
                className="w-full bg-[#05080f] border border-border rounded-lg px-3 py-2 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-primary-500 font-mono"
              />
            </div>
          </div>

          <div className="p-3 rounded-lg bg-surface-raised border border-border text-xs text-slate-400 space-y-1">
            <span className="font-semibold text-slate-300 block">Security Policy Active:</span>
            <p>• Disposable workspace copies prevent direct corruption of working repositories.</p>
            <p>• Secrets and API keys are redacted automatically before prompt construction and log storage.</p>
            <p>• Command allowlist permits only non-destructive pytest and coverage subprocesses.</p>
          </div>
        </div>

        <div className="flex items-center justify-between pt-2">
          {savedSuccess ? (
            <span className="text-xs text-emerald-400 flex items-center gap-1.5 font-medium">
              <CheckCircle2 className="w-4 h-4" /> Settings updated successfully
            </span>
          ) : (
            <span className="text-xs text-slate-500">Changes take effect immediately on next agent execution.</span>
          )}

          <button
            type="submit"
            disabled={loading}
            className="px-5 py-2 rounded-lg bg-primary-500 hover:bg-primary-400 text-slate-950 text-xs font-semibold shadow-md shadow-cyan-950 transition-all disabled:opacity-50"
          >
            {loading ? "Saving..." : "Save Settings"}
          </button>
        </div>
      </form>
    </div>
  );
};
