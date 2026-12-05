import { useState, useRef, useEffect } from 'react';
import MessageBubble from './MessageBubble';
import WelcomeBanner from './WelcomeBanner';
import { sendChatMessage } from '../api/chatApi';

export default function ChatWindow({ chatId, filters, messages, onMessagesChange }) {
    const [input, setInput] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState(null);
    const [streamingEnabled, setStreamingEnabled] = useState(true);
    const scrollRef = useRef(null);
    const messagesEndRef = useRef(null);
    const inputRef = useRef(null);
    const shouldAutoScrollRef = useRef(true);
    const messagesRef = useRef(Array.isArray(messages) ? messages : []);

    const hasActiveFilters = (filters?.sources?.length ?? 0) > 0 || (filters?.categories?.length ?? 0) > 0;
    const safeMessages = Array.isArray(messages) ? messages : [];
    const isEmptyState = safeMessages.length === 1 && !isLoading;

    useEffect(() => {
        messagesRef.current = safeMessages;
    }, [safeMessages]);

    useEffect(() => {
        setError(null);
        setIsLoading(false);
        setInput('');
        shouldAutoScrollRef.current = true;
    }, [chatId]);

    // Auto-scroll with smooth behavior
    useEffect(() => {
        if (!shouldAutoScrollRef.current) return;
        const el = scrollRef.current;
        if (!el) return;
        el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    }, [safeMessages, isLoading]);

    useEffect(() => {
        inputRef.current?.focus();
    }, []);

    async function handleSend(providedQuestion) {
        const question = providedQuestion !== undefined ? providedQuestion : input.trim();
        if (!question || isLoading) return;

        const userMsg = {
            id: `user-${Date.now()}`,
            role: 'user',
            text: question,
            timestamp: _now(),
        };
        const nextAfterUser = [...messagesRef.current, userMsg];
        messagesRef.current = nextAfterUser;
        onMessagesChange && onMessagesChange(nextAfterUser);
        if (providedQuestion === undefined) setInput('');
        setError(null);
        setIsLoading(true);

        try {
            const lastSession = [...messagesRef.current].reverse().find((m) => m.sessionId)?.sessionId ?? null;
            const data = await sendChatMessage(
                question,
                { sources: filters.sources, categories: filters.categories },
                false,
                undefined,
                undefined,
                lastSession,
            );

            const botMsg = {
                id: `bot-${Date.now()}`,
                role: 'bot',
                text: data.answer,
                sources: data.sources || [],
                intent: data.intent || 'simple',
                sessionId: data.session_id || null,
                timestamp: _now(),
            };
            const nextAfterBot = [...messagesRef.current, botMsg];
            messagesRef.current = nextAfterBot;
            onMessagesChange && onMessagesChange(nextAfterBot);
        } catch (err) {
            setError(_formatError(err));
        } finally {
            setIsLoading(false);
            inputRef.current?.focus();
        }
    }

    function handleKeyDown(e) {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleSend();
        }
    }

    function handleScroll() {
        const el = scrollRef.current;
        if (!el) return;
        const distanceToBottom = el.scrollHeight - (el.scrollTop + el.clientHeight);
        shouldAutoScrollRef.current = distanceToBottom < 120;
    }

    return (
        <div className="flex flex-col h-full relative">
            <div
                ref={scrollRef}
                onScroll={handleScroll}
                className="flex-1 overflow-y-auto px-4 py-5 pb-28"
                id="chat-messages"
            >
                <div className="max-w-[800px] mx-auto min-h-full flex flex-col">
                    <div className={`${isEmptyState ? 'flex-1 flex flex-col justify-center space-y-5 py-6' : 'space-y-5'}`}>
                        {hasActiveFilters && !isEmptyState && (
                            <div className="sticky top-3 z-10">
                                <div className="rounded-lg border border-[var(--border-color)] bg-[var(--bg-elevated)] backdrop-blur-md px-4 py-2.5 shadow-[var(--shadow-sm)]">
                                    <p className="text-xs text-[var(--text-secondary)]">
                                        Đang áp dụng bộ lọc. Nếu kết quả quá ít, hãy thử bớt lọc ở Sidebar.
                                    </p>
                                </div>
                            </div>
                        )}

                        {hasActiveFilters && isEmptyState && (
                            <div className="animate-fadeInUp">
                                <div className="rounded-lg border border-[var(--border-color)] bg-[var(--bg-elevated)] backdrop-blur-md px-4 py-2.5 shadow-[var(--shadow-sm)]">
                                    <p className="text-xs text-[var(--text-secondary)]">
                                        Đang áp dụng bộ lọc. Nếu kết quả quá ít, hãy thử bớt lọc ở Sidebar.
                                    </p>
                                </div>
                            </div>
                        )}

                        {safeMessages.map((msg) => (
                            <MessageBubble key={msg.id} message={msg} />
                        ))}

                        {isEmptyState && (
                            <WelcomeBanner onSuggestionClick={(q) => handleSend(q)} />
                        )}

                        {isLoading && (
                            <div className="flex justify-start animate-fadeInUp" id="loading-indicator">
                                <div className="bg-[var(--bg-elevated)] backdrop-blur-md border border-[var(--border-color)] rounded-lg px-5 py-3.5 flex items-center gap-2 shadow-[var(--shadow-sm)]">
                                    <span className="typing-dot"></span>
                                    <span className="typing-dot"></span>
                                    <span className="typing-dot"></span>
                                    <span className="text-xs text-[var(--text-muted)] ml-2">Đang xử lý...</span>
                                </div>
                            </div>
                        )}

                        <div ref={messagesEndRef} />
                    </div>
                </div>
            </div>

            {error && (
                <div className="pointer-events-none absolute left-0 right-0 bottom-24 px-4 z-20">
                    <div className="max-w-[800px] mx-auto">
                        <div
                            className="pointer-events-auto rounded-lg border border-red-200 dark:border-red-800 bg-red-50/90 dark:bg-red-950/35 backdrop-blur-md px-4 py-3 shadow-[var(--shadow-sm)] flex items-start justify-between gap-3 animate-fadeInUp"
                            id="error-banner"
                        >
                            <div className="min-w-0">
                                <p className="text-xs font-semibold text-red-700 dark:text-red-300">
                                    Không thể tải dữ liệu
                                </p>
                                <p className="text-xs text-red-700/80 dark:text-red-300/80 mt-0.5 break-words">
                                    {error}
                                </p>
                            </div>
                            <button
                                type="button"
                                onClick={() => setError(null)}
                                className="shrink-0 rounded-lg px-4 py-2 text-red-700/70 hover:text-red-700 dark:text-red-300/70 dark:hover:text-red-300 hover:bg-red-100/60 dark:hover:bg-red-900/30 transition-colors focus:ring-2 focus:ring-[var(--ring)] min-h-[44px] flex items-center justify-center"
                                aria-label="Đóng thông báo lỗi"
                                title="Đóng"
                            >
                                x
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* Input bar */}
            <div className="border-t border-[var(--border-color)] bg-[var(--bg-elevated)] backdrop-blur-md p-4 transition-theme">
                <div className="flex items-end gap-3 max-w-[800px] mx-auto">
                    <textarea
                        ref={inputRef}
                        id="chat-input"
                        rows={1}
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        onKeyDown={handleKeyDown}
                        placeholder="Nhập câu hỏi về tin tức..."
                        disabled={isLoading}
                        className="flex-1 resize-none px-4 py-3 rounded-lg bg-[var(--bg-secondary)] text-[var(--text-primary)] border border-[var(--border-color)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--ring)] focus:border-[var(--accent)] disabled:opacity-50 transition-theme text-sm leading-relaxed max-h-32 shadow-[var(--shadow-sm)]"
                        onInput={(e) => {
                            e.target.style.height = 'auto';
                            e.target.style.height = Math.min(e.target.scrollHeight, 128) + 'px';
                        }}
                    />

                    <button
                        id="streaming-btn"
                        type="button"
                        onClick={() => setStreamingEnabled(s => !s)}
                        title={streamingEnabled ? 'Tắt streaming' : 'Bật streaming'}
                        aria-label="Toggle streaming"
                        className={`px-4 py-3 rounded-lg text-sm font-medium transition-all duration-200 active:scale-95 shadow-[var(--shadow-sm)] focus:ring-2 focus:ring-[var(--ring)] disabled:opacity-40 disabled:cursor-not-allowed min-h-[44px] ${
                          streamingEnabled
                            ? 'bg-[var(--accent)] text-white'
                            : 'bg-[var(--bg-secondary)] text-[var(--text-secondary)] border border-[var(--border-color)] hover:bg-[var(--bg-elevated)] hover:text-[var(--accent)]'
                        }`}
                    >
                        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                            <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
                        </svg>
                    </button>

                    <button
                        id="send-btn"
                        onClick={() => handleSend()}
                        disabled={isLoading || !input.trim()}
                        className="px-4 py-3 rounded-lg font-semibold text-sm bg-[var(--accent)] text-white hover:bg-[var(--accent-hover)] disabled:opacity-40 disabled:cursor-not-allowed transition-all duration-200 active:scale-95 min-w-[72px] shadow-[var(--shadow-md)] focus:ring-2 focus:ring-[var(--ring)]"
                    >
                        {isLoading ? (
                            <span className="inline-block w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                        ) : (
                            <span className="inline-flex items-center gap-2">
                                Gửi
                                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                                    <path d="M22 2L11 13" />
                                    <path d="M22 2L15 22l-4-9-9-4 20-7z" />
                                </svg>
                            </span>
                        )}
                    </button>
                </div>
                <div className="max-w-[800px] mx-auto mt-2">
                    <p className="text-[10px] text-[var(--text-muted)]">
                        Trả lời được tạo từ dữ liệu crawl RSS và có thể sai sót. Hãy mở "Nguồn tham khảo" để đối chiếu.
                    </p>
                </div>
            </div>
        </div>
    );
}

function _now() {
    return new Date().toLocaleTimeString('vi-VN', {
        hour: '2-digit',
        minute: '2-digit',
    });
}

function _formatError(err) {
    const raw = (err && typeof err === 'object' && 'message' in err) ? String(err.message) : '';
    const msg = raw.trim();
    if (!msg) return 'Không thể kết nối đến máy chủ. Vui lòng thử lại.';
    if (/load failed/i.test(msg)) return 'Kết nối thất bại. Vui lòng kiểm tra backend và thử lại.';
    if (/failed to fetch/i.test(msg)) return 'Không thể kết nối đến máy chủ. Vui lòng thử lại.';
    return msg;
}
