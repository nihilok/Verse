import React, { useEffect, useState } from "react";
import { MessageCircle } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import ChatInterface from "./ChatInterface";
import type { ChatMessage, StandaloneChatMessage } from "../types";
import { generatePassageURL } from "@/lib/urlParser";

interface ChatModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
  subtitle?: string;
  passageText?: string;
  passageReference?: string;
  passageParams?: {
    book: string;
    chapter: number;
    verseStart?: number;
    verseEnd?: number;
    translation?: string;
  };
  messages: ChatMessage[] | StandaloneChatMessage[];
  onSendMessage: (message: string) => Promise<void>;
  loading: boolean;
  streamingMessage?: string;
  error?: string | null;
}

const ChatModal: React.FC<ChatModalProps> = ({
  open,
  onOpenChange,
  title = "Chat",
  subtitle,
  passageText,
  passageReference,
  passageParams,
  messages,
  onSendMessage,
  loading,
  streamingMessage,
  error,
}) => {
  const [mobileViewport, setMobileViewport] = useState<{
    top: number;
    height: number;
  } | null>(null);

  useEffect(() => {
    const vv = window.visualViewport;
    if (!open || !vv || window.innerWidth >= 640) {
      setMobileViewport(null);
      return;
    }
    const update = () =>
      setMobileViewport({ top: vv.offsetTop, height: vv.height });
    update();
    vv.addEventListener("resize", update);
    vv.addEventListener("scroll", update);
    return () => {
      vv.removeEventListener("resize", update);
      vv.removeEventListener("scroll", update);
    };
  }, [open]);
  // Format reference with verse range if available
  const formattedReference = React.useMemo(() => {
    if (!passageParams) return passageReference;

    const { book, chapter, verseStart, verseEnd, translation } = passageParams;
    let ref = `${book} ${chapter}`;

    if (verseStart && verseEnd && verseStart !== verseEnd) {
      ref += `:${verseStart}-${verseEnd}`;
    } else if (verseStart) {
      ref += `:${verseStart}`;
    }

    if (translation) {
      ref += ` (${translation})`;
    }

    return ref;
  }, [passageParams, passageReference]);

  // Generate passage URL if we have params
  const passageUrl = React.useMemo(() => {
    if (!passageParams) return null;
    return generatePassageURL(passageParams);
  }, [passageParams]);

  const handleReferenceClick = () => {
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="top-0 left-0 translate-x-0 translate-y-0 w-full max-w-none h-[100dvh] max-h-none rounded-none sm:top-[50%] sm:left-[50%] sm:-translate-x-1/2 sm:-translate-y-1/2 sm:max-w-3xl sm:max-h-[90vh] sm:h-auto sm:rounded-lg overflow-hidden flex flex-col gap-2"
        style={
          mobileViewport != null
            ? {
                top: `${mobileViewport.top}px`,
                height: `${mobileViewport.height}px`,
              }
            : undefined
        }
      >
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-2xl">
            <MessageCircle size={28} className="text-primary" />
            {title}
          </DialogTitle>
          {subtitle && (
            <p className="text-sm text-muted-foreground mt-1">{subtitle}</p>
          )}
        </DialogHeader>

        {/* Passage quote - shown at top if provided */}
        {passageText && (formattedReference || passageReference) && (
          <div className="p-4 rounded-lg bg-muted/50 border border-border">
            {passageUrl ? (
              <Link
                to={passageUrl}
                onClick={handleReferenceClick}
                className="font-semibold text-sm mb-2 text-primary hover:underline block"
              >
                {formattedReference}
              </Link>
            ) : (
              <h3 className="font-semibold text-sm mb-2 text-primary">
                {formattedReference}
              </h3>
            )}
            <p className="italic text-sm leading-relaxed">"{passageText}"</p>
          </div>
        )}

        <div className="flex-1 overflow-hidden flex flex-col min-h-0">
          <ChatInterface
            messages={messages}
            onSendMessage={onSendMessage}
            loading={loading}
            streamingMessage={streamingMessage}
            onNavigate={() => onOpenChange(false)}
            error={error}
          />
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default ChatModal;
