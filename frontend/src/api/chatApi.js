// Trong Docker: nginx proxy /chat, /stats, /health về backend → dùng URL tương đối (empty).
// Trong dev local: Vite proxy cũng handle → vẫn dùng empty.
// Nếu muốn override (e.g., staging), set VITE_API_BASE trong .env
const API_BASE = import.meta.env.VITE_API_BASE || '';

/**
 * Send a chat question to the backend RAG pipeline.
 * @param {string} question
 * @param {{ sources?: string[], categories?: string[] }} filters
 * @param {boolean} [stream=false] - Enable streaming mode
 * @param {function} [onToken] - Callback for each token when streaming
 * @param {function} [onDone] - Callback when streaming completes
 * @param {string|null} [sessionId] - session_id from the previous answer, keeps conversation history on the server
 * @returns {Promise<{ answer: string, sources: Array, intent: string, session_id: string }>} when not streaming
 */
export async function sendChatMessage(question, filters = {}, stream = false, onToken, onDone, sessionId = null) {
    const url = `${API_BASE}/chat${stream ? '?stream=true' : ''}`;
    const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            question,
            filters: {
                sources: filters.sources || [],
                categories: filters.categories || [],
            },
            session_id: sessionId || null,
        }),
    });

    if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(
            errorData.detail || `Server error (${response.status})`
        );
    }

    if (stream && response.body && onToken && onDone) {
        // Handle streaming
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        try {
            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split('\n\n');
                buffer = lines.pop() || ''; // keep incomplete line in buffer
                for (const line of lines) {
                    if (line.startsWith('data: ')) {
                        const jsonStr = line.slice(6).trim();
                        if (!jsonStr) continue;
                        try {
                            const data = JSON.parse(jsonStr);
                            if (data.token) {
                                onToken(data.token);
                            }
                            if (data.done) {
                                onDone(data.done);
                                return; // exit loop after done
                            }
                        } catch (e) {
                            console.warn('Failed to parse SSE data:', e, jsonStr);
                        }
                    }
                }
            }
        } finally {
            reader.releaseLock();
        }
        return; // streaming handled via callbacks
    }

    // Non-streaming: return JSON
    return response.json();
}

/**
 * Fetch crawl / vector store statistics.
 * @returns {Promise<{ total_articles: number, total_chunks: number, last_crawled_at: string|null, sources_breakdown: object, categories_breakdown: object }>}
 */
export async function fetchStats() {
    const response = await fetch(`${API_BASE}/stats`);

    if (!response.ok) {
        throw new Error(`Failed to fetch stats (${response.status})`);
    }

    return response.json();
}
