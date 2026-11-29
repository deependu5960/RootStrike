"use client";

import { useState } from "react";

const ROLES = [
  { key: "strategic", label: "Strategic assistant", description: "General questions and assessment planning." },
  { key: "operational", label: "Operational assistant", description: "Execution support when hybrid mode is enabled." },
];

function RoleSettings({ role, value, providers }) {
  const [provider, setProvider] = useState(value.provider);
  const models = providers[provider]?.models ?? [];
  const [model, setModel] = useState(() => models.some((option) => option.id === value.model) ? value.model : (models[0]?.id ?? ""));
  const keyConfigured = value.configured && provider === value.provider;

  return (
    <fieldset className="provider-card">
      <legend>{role.label}</legend>
      <p>{role.description}</p>
      <label>Provider
        <select name={`${role.key}_provider`} value={provider} onChange={(event) => { const next = event.target.value; setProvider(next); setModel(providers[next]?.models[0]?.id ?? ""); }}>
          {Object.entries(providers).map(([id, item]) => <option key={id} value={id}>{item.label}</option>)}
        </select>
      </label>
      <label>Model
        <select name={`${role.key}_model`} value={model} onChange={(event) => setModel(event.target.value)}>
          {models.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
        </select>
      </label>
      <label>API key
        <input name={`${role.key}_api_key`} type="password" autoComplete="new-password" placeholder={keyConfigured ? "Saved · leave blank to keep" : "Paste your provider API key"} />
      </label>
      <small className={keyConfigured ? "key-state ready" : "key-state"}>{keyConfigured ? "API key saved" : "API key required for chat"}</small>
    </fieldset>
  );
}

export default function SettingsDialog({ settings, onApply, onClose }) {
  const providers = settings.providers ?? {};
  const [saving, setSaving] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const payload = { llm_mode: form.get("llm_mode") };
    for (const role of ROLES) {
      const prefix = role.key;
      const config = { provider: form.get(`${prefix}_provider`), model: form.get(`${prefix}_model`) };
      const key = form.get(`${prefix}_api_key`);
      if (key) config.api_key = key;
      payload[prefix] = config;
    }
    setSaving(true);
    try { await onApply(payload); } finally { setSaving(false); }
  }

  return (
    <div className="settings-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <form className="settings-dialog" onSubmit={submit}>
        <header className="dialog-head">
          <div><div className="eyebrow">PREFERENCES</div><h2>Model settings</h2><p>Connect a provider and choose a model. Keys stay on this device.</p></div>
          <button className="close" type="button" onClick={onClose} aria-label="Close settings">×</button>
        </header>
        <label className="mode-field">Assistant mode
          <select name="llm_mode" defaultValue={settings.llm_mode}>
            <option value="single">Single assistant · strategic configuration</option>
            <option value="hybrid">Hybrid · separate strategic and operational models</option>
          </select>
        </label>
        <div className="role-grid">
          {ROLES.map((role) => <RoleSettings key={role.key} role={role} value={settings[role.key]} providers={providers} />)}
        </div>
        <footer className="dialog-actions"><span>Provider requests go directly to the selected service.</span><div><button className="outline" type="button" onClick={onClose} disabled={saving}>Cancel</button><button className="primary" type="submit" disabled={saving}>{saving ? "Applying…" : "Apply settings"}</button></div></footer>
      </form>
    </div>
  );
}
