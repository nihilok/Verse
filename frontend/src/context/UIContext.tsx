/* eslint-disable react-refresh/only-export-components */
import React, { createContext, useContext, useState, useEffect } from "react";

interface UIState {
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
  toggleSidebar: () => void;
  isDesktop: boolean;
}

const UIContext = createContext<UIState | undefined>(undefined);

export function UIProvider({ children }: { children: React.ReactNode }) {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [isDesktop, setIsDesktop] = useState(true);

  const value = {
    sidebarOpen,
    setSidebarOpen,
    toggleSidebar: () => setSidebarOpen((prev) => !prev),
    isDesktop,
  };

  useEffect(() => {
    const checkIsDesktop = () => window.innerWidth >= 1024;
    let prevIsDesktop = checkIsDesktop();
    setIsDesktop(prevIsDesktop);
    setSidebarOpen(prevIsDesktop);

    const handleResize = () => {
      const desktop = checkIsDesktop();
      // Only update sidebar state when crossing the desktop/mobile breakpoint;
      // mobile soft keyboards trigger vertical resize events while staying below 1024px.
      if (desktop !== prevIsDesktop) {
        prevIsDesktop = desktop;
        setIsDesktop(desktop);
        setSidebarOpen(desktop);
      }
    };

    window.addEventListener("resize", handleResize);
    return () => window.removeEventListener("resize", handleResize);
  }, []);

  return <UIContext.Provider value={value}>{children}</UIContext.Provider>;
}

export const useUI = () => {
  const context = useContext(UIContext);
  if (context === undefined)
    throw new Error("useUI must be used within a UIProvider");
  return context;
};
