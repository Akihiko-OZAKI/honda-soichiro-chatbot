// 大前研一チャットボット用JavaScript

document.addEventListener('DOMContentLoaded', function() {
    const chatMessages = document.getElementById('chatMessages');
    const messageInput = document.getElementById('messageInput');
    const sendButton = document.getElementById('sendButton');
    const confidenceNotice = document.getElementById('confidenceNotice');

    // メッセージ送信処理
    async function sendMessage() {
        const message = messageInput.value.trim();
        if (!message) return;

        // ユーザーメッセージを表示
        addMessage(message, 'user');
        messageInput.value = '';

        // 処理中状態を設定
        setProcessingState(true);
        
        // 処理中メッセージを表示
        const processingMessage = addMessage('🤔 大前研一が考え中...', 'bot');

        try {
            const response = await fetch('/chat', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ message: message })
            });

            const data = await response.json();

            // 処理中メッセージを削除
            processingMessage.remove();

            if (data.success) {
                // ボットの応答を表示
                addMessage(data.response, 'bot');
                
                // 信頼度が低い場合の警告表示
                if (data.confidence && data.confidence < 0.7) {
                    showConfidenceWarning();
                }
            } else {
                addMessage('申し訳ございません。エラーが発生しました。', 'bot');
            }
        } catch (error) {
            console.error('Error:', error);
            processingMessage.remove();
            addMessage('申し訳ございません。通信エラーが発生しました。', 'bot');
        } finally {
            setProcessingState(false);
        }
    }

    // メッセージをチャットに追加
    function addMessage(text, sender) {
        const messageDiv = document.createElement('div');
        messageDiv.className = `message ${sender}-message`;
        
        const contentDiv = document.createElement('div');
        contentDiv.className = 'message-content';
        
        // 言語を検出して適切に表示
        const isJapanese = /[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FAF]/.test(text);
        const isEnglish = /^[a-zA-Z\s.,!?;:'"()-]+$/.test(text);
        
        if (isJapanese && isEnglish) {
            // 両方の言語が含まれている場合
            const lines = text.split('\n');
            lines.forEach(line => {
                if (line.trim()) {
                    const p = document.createElement('p');
                    if (/[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FAF]/.test(line)) {
                        p.className = 'japanese';
                    } else {
                        p.className = 'english';
                    }
                    p.textContent = line;
                    contentDiv.appendChild(p);
                }
            });
        } else if (isJapanese) {
            // 日本語のみ
            const p = document.createElement('p');
            p.className = 'japanese';
            p.textContent = text;
            contentDiv.appendChild(p);
        } else {
            // 英語のみ
            const p = document.createElement('p');
            p.className = 'english';
            p.textContent = text;
            contentDiv.appendChild(p);
        }
        
        messageDiv.appendChild(contentDiv);
        chatMessages.appendChild(messageDiv);
        
        // スクロールを最下部に
        chatMessages.scrollTop = chatMessages.scrollHeight;
        
        return messageDiv;
    }

    // 処理中状態の設定
    function setProcessingState(isProcessing) {
        sendButton.disabled = isProcessing;
        messageInput.disabled = isProcessing;
        
        if (isProcessing) {
            sendButton.textContent = '送信中...';
        } else {
            sendButton.textContent = '送信 / Send';
        }
    }

    // 信頼度警告の表示
    function showConfidenceWarning() {
        confidenceNotice.style.display = 'block';
        setTimeout(() => {
            confidenceNotice.style.display = 'none';
        }, 5000);
    }

    // イベントリスナーの設定
    sendButton.addEventListener('click', sendMessage);
    
    messageInput.addEventListener('keypress', function(e) {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    // 入力フィールドのフォーカス
    messageInput.focus();
}); 