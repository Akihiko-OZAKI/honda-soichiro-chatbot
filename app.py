"""
簡略化された本田宗一郎チャットボット - メインアプリケーション
"""

import os
import json
from flask import Flask, request, jsonify, render_template
import logging

# カスタムモジュールのインポート
from vector_store import VectorStore
from chat_bot import ChatBot

# ログ設定
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Flaskアプリケーションの初期化
app = Flask(__name__)

# グローバル変数
vector_store = None
chat_bot = None

def init_components():
    """コンポーネントの初期化"""
    global vector_store, chat_bot
    
    try:
        # ベクトルストアの初期化（要約ベクトルDBを使用）
        vector_store = VectorStore(persist_directory="./chroma_db_summary")
        logger.info("要約ベクトルDBを使用します")
        
        # Ollamaを使用するため、APIキーは不要
        chat_bot = ChatBot(api_key=None)
        
        logger.info("すべてのコンポーネントが正常に初期化されました")
        return True
        
    except Exception as e:
        logger.error(f"コンポーネント初期化エラー: {str(e)}")
        return False

# コンポーネントの初期化
if not init_components():
    logger.error("コンポーネントの初期化に失敗しました")
    exit(1)

@app.route('/')
def index():
    """メインページ"""
    return render_template('index.html')

@app.route('/chat', methods=['POST'])
def chat():
    """チャットAPI"""
    try:
        data = request.get_json()
        message = data.get('message', '').strip()
        
        if not message:
            return jsonify({'success': False, 'error': 'メッセージが空です'})
        
        logger.info(f"受信メッセージ: {message}")
        
        # 言語を検出
        detected_lang = chat_bot.detect_language(message)
        logger.info(f"検出された言語: {detected_lang}")
        
        # ベクトル検索
        similar_docs = vector_store.search_similar(message, n_results=3)
        logger.info(f"検索結果: {len(similar_docs)}件")
        
        # チャットボットで回答生成
        response_data = chat_bot.generate_response(message, similar_docs)
        
        return jsonify({
            'success': True,
            'response': response_data['response'],
            'sources': response_data['sources'],
            'confidence': response_data['confidence']
        })
        
    except Exception as e:
        logger.error(f"チャットエラー: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})

@app.route('/health')
def health():
    """ヘルスチェック"""
    return jsonify({'status': 'healthy', 'message': '本田宗一郎チャットボットが正常に動作しています'})

if __name__ == '__main__':
    logger.info("本田宗一郎チャットボットを起動します...")
    app.run(debug=True, host='127.0.0.1', port=5000) 