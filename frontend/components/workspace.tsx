"use client";

import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

export type View = "chat" | "tasks" | "tools";
export type Actions = { newConversation?: () => void; openSettings?: () => void };

type Workspace = {
  view: View;
  setView: (view: View) => void;
  collapsed: boolean;
  toggleSidebar: () => void;
  tasksCount: number;
  setTasksCount: (count: number) => void;
  status: string;
  setStatus: (status: string) => void;
  registerActions: (actions: Actions) => void;
  runAction: (name: keyof Actions) => void;
};

const WorkspaceContext = createContext<Workspace | null>(null);

export function useWorkspace() {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("useWorkspace must be used inside <WorkspaceProvider>");
  return value;
}

const STORAGE_KEY = "rootstrike.sidebar.collapsed";

/** Owns the app shell (sidebar + main grid), the Ctrl/Cmd+B shortcut and the state
 *  shared between the sidebar (rendered in layout.tsx) and the page. */
export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [view, setView] = useState<View>("chat");
  const [collapsed, setCollapsed] = useState(false);
  const [tasksCount, setTasksCount] = useState(0);
  const [status, setStatus] = useState("Connecting");
  const actions = useRef<Actions>({});

  // restore the saved sidebar state; start collapsed on small screens
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved !== null) setCollapsed(saved === "1");
    } catch {}
    if (window.matchMedia("(max-width: 860px)").matches) setCollapsed(true);
  }, []);

  const toggleSidebar = useCallback(() => {
    setCollapsed((previous) => {
      const next = !previous;
      try { window.localStorage.setItem(STORAGE_KEY, next ? "1" : "0"); } catch {}
      return next;
    });
  }, []);

  // Ctrl+B (Cmd+B on macOS) toggles the sidebar
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === "b") {
        event.preventDefault();
        toggleSidebar();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggleSidebar]);

  const registerActions = useCallback((next: Actions) => { actions.current = next; }, []);
  const runAction = useCallback((name: keyof Actions) => { actions.current[name]?.(); }, []);

  const value = useMemo<Workspace>(
    () => ({ view, setView, collapsed, toggleSidebar, tasksCount, setTasksCount, status, setStatus, registerActions, runAction }),
    [view, collapsed, toggleSidebar, tasksCount, status, registerActions, runAction]
  );

  return (
    <WorkspaceContext.Provider value={value}>
      <div className="app-shell" data-collapsed={collapsed}>{children}</div>
    </WorkspaceContext.Provider>
  );
}
