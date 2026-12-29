import { describe, it, expect, beforeEach } from "vitest";
import { render, screen, fireEvent, act } from "@testing-library/react";
import { UIProvider, useUI } from "../UIContext";

function TestConsumer() {
  const { sidebarOpen, setSidebarOpen, isDesktop } = useUI();
  return (
    <div>
      <span data-testid="sidebar-open">{String(sidebarOpen)}</span>
      <span data-testid="is-desktop">{String(isDesktop)}</span>
      <button onClick={() => setSidebarOpen(true)}>open</button>
      <button onClick={() => setSidebarOpen(false)}>close</button>
    </div>
  );
}

function setViewport(width: number, height: number) {
  Object.defineProperty(window, "innerWidth", {
    writable: true,
    configurable: true,
    value: width,
  });
  Object.defineProperty(window, "innerHeight", {
    writable: true,
    configurable: true,
    value: height,
  });
}

describe("UIContext", () => {
  beforeEach(() => {
    setViewport(390, 844);
  });

  it("initializes closed on mobile and open on desktop", () => {
    const { unmount } = render(
      <UIProvider>
        <TestConsumer />
      </UIProvider>,
    );

    expect(screen.getByTestId("is-desktop").textContent).toBe("false");
    expect(screen.getByTestId("sidebar-open").textContent).toBe("false");
    unmount();

    setViewport(1280, 800);
    render(
      <UIProvider>
        <TestConsumer />
      </UIProvider>,
    );

    expect(screen.getByTestId("is-desktop").textContent).toBe("true");
    expect(screen.getByTestId("sidebar-open").textContent).toBe("true");
  });

  it("keeps mobile sidebar open when resize does not cross desktop breakpoint (e.g. soft keyboard)", () => {
    render(
      <UIProvider>
        <TestConsumer />
      </UIProvider>,
    );

    fireEvent.click(screen.getByText("open"));
    expect(screen.getByTestId("sidebar-open").textContent).toBe("true");

    // Simulate soft keyboard opening: height shrinks, width stays mobile
    act(() => {
      setViewport(390, 500);
      window.dispatchEvent(new Event("resize"));
    });

    expect(screen.getByTestId("is-desktop").textContent).toBe("false");
    expect(screen.getByTestId("sidebar-open").textContent).toBe("true");
  });

  it("updates sidebar state when crossing between desktop and mobile breakpoints", () => {
    setViewport(1280, 800);
    render(
      <UIProvider>
        <TestConsumer />
      </UIProvider>,
    );

    expect(screen.getByTestId("is-desktop").textContent).toBe("true");
    expect(screen.getByTestId("sidebar-open").textContent).toBe("true");

    act(() => {
      setViewport(390, 844);
      window.dispatchEvent(new Event("resize"));
    });

    expect(screen.getByTestId("is-desktop").textContent).toBe("false");
    expect(screen.getByTestId("sidebar-open").textContent).toBe("false");

    act(() => {
      setViewport(1280, 800);
      window.dispatchEvent(new Event("resize"));
    });

    expect(screen.getByTestId("is-desktop").textContent).toBe("true");
    expect(screen.getByTestId("sidebar-open").textContent).toBe("true");
  });
});
