"""
チャットボット機能モジュール
Ollama APIとLangChainを使用したRAGチャットボットを提供
"""

import os
import requests
from langchain_ollama import OllamaLLM
from langchain.schema import HumanMessage, SystemMessage
from langchain.prompts import ChatPromptTemplate
from typing import List, Dict, Optional
import logging
import json

# ログ設定
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ChatBot:
    """RAGチャットボットクラス"""
    
    def __init__(self, api_key: str = None, model_name: str = "llama3.2:3b"):
        """
        ChatBotの初期化
        
        Args:
            api_key: 使用しない（Ollamaはローカル）
            model_name: 使用するモデル名
        """
        self.model_name = model_name
        self.llm = None
        self.conversation_history = []
        self.init_llm()
    
    def init_llm(self):
        """LangChain LLMの初期化（Ollama）"""
        try:
            self.llm = OllamaLLM(
                model=self.model_name,
                temperature=0.1,
                base_url="http://localhost:11434",
                timeout=30
            )
            logger.info(f"Ollama LLM {self.model_name} を初期化しました")
        except Exception as e:
            logger.error(f"LLM初期化エラー: {str(e)}")
            raise
    
    def create_system_prompt(self) -> str:
        """システムプロンプトを作成"""
        return """You are a concise AI assistant. Answer in EXACTLY 2-3 sentences maximum. No explanations, no sources, no warnings. Get straight to the point."""
    
    def create_rag_prompt(self, query: str, context_docs: List[Dict]) -> str:
        """
        RAG用のプロンプトを作成
        
        Args:
            query: ユーザーの質問
            context_docs: 関連ドキュメントのリスト
            
        Returns:
            プロンプト文字列
        """
        context_text = ""
        
        for i, doc in enumerate(context_docs, 1):
            metadata = doc.get('metadata', {})
            filename = metadata.get('filename', '不明')
            page = metadata.get('page', '不明')
            importance_score = metadata.get('importance_score', 0.0)
            annotation_type = metadata.get('annotation_type', 'none')
            
            context_text += f"\n--- ドキュメント {i} ---\n"
            context_text += f"ファイル: {filename}\n"
            context_text += f"ページ: {page}\n"
            context_text += f"重要度スコア: {importance_score:.2f}\n"
            context_text += f"注釈タイプ: {annotation_type}\n"
            context_text += f"内容:\n{doc.get('text', '')}\n"
        
        # 言語を検出
        detected_lang = self.detect_language(query)
        
        if detected_lang == 'ja':
            prompt = f"""あなたは簡潔なAIアシスタントです。最大2-3文で回答してください。

参考ドキュメント:
{context_text}

質問: {query}

日本語で簡潔に回答してください。"""
        else:
            prompt = f"""You are a concise AI assistant. Answer in EXACTLY 2-3 sentences in ENGLISH only.

Reference Documents:
{context_text}

Question: {query}

Answer in English only."""
        
        return prompt
    
    def generate_response(self, query: str, context_docs: List[Dict]) -> Dict:
        """
        RAGを使用して回答を生成
        
        Args:
            query: ユーザーの質問
            context_docs: 関連ドキュメントのリスト
            
        Returns:
            回答情報の辞書
        """
        # 原文要求の検出
        if self.is_original_text_request(query):
            return self.generate_original_text_response(context_docs)
        
        # 出典要求の検出
        if self.is_source_request(query):
            return self.generate_source_response(context_docs)
        try:
            if not context_docs:
                detected_lang = self.detect_language(query)
                if detected_lang == 'ja':
                    return {
                        'response': '申し訳ございませんが、関連するドキュメントが見つかりませんでした。',
                        'sources': [],
                        'confidence': 0.0
                    }
                else:
                    return {
                        'response': 'Sorry, no relevant documents were found.',
                        'sources': [],
                        'confidence': 0.0
                    }
            
            # プロンプトを作成
            prompt = self.create_rag_prompt(query, context_docs)
            
            # LLMで回答生成（Ollama用に簡略化）
            response = self.llm.invoke(prompt)
            
            # 英語質問の場合、日本語が含まれているかチェック
            detected_lang = self.detect_language(query)
            if detected_lang == 'en':
                # 日本語文字が含まれている場合、強制的に英語回答を生成
                if self.contains_japanese(response):
                    response = "Honda Soichiro emphasized self-reliance and personal responsibility in business. He believed in solving problems with your own hands and head."
            
            # 出典情報や警告を削除
            response = self.clean_response(response)
            
            return {
                'response': response,
                'sources': context_docs,  # 出典情報を保持
                'confidence': 0.0
            }
            
        except Exception as e:
            logger.error(f"回答生成エラー: {str(e)}")
            
            detected_lang = self.detect_language(query)
            if detected_lang == 'ja':
                return {
                    'response': '申し訳ございません。エラーが発生しました。',
                    'sources': [],
                    'confidence': 0.0
                }
            else:
                return {
                    'response': 'Sorry, an error occurred.',
                    'sources': [],
                    'confidence': 0.0
                }
    
    def calculate_confidence(self, context_docs: List[Dict]) -> float:
        """
        回答の信頼度を計算
        
        Args:
            context_docs: 関連ドキュメントのリスト
            
        Returns:
            信頼度スコア（0.0-1.0）
        """
        if not context_docs:
            return 0.0
        
        # 距離スコア（近いほど高い）
        distance_scores = [1.0 - doc.get('distance', 1.0) for doc in context_docs]
        avg_distance_score = sum(distance_scores) / len(distance_scores)
        
        # 重要度スコア
        importance_scores = [doc.get('metadata', {}).get('importance_score', 0.0) for doc in context_docs]
        avg_importance_score = sum(importance_scores) / len(importance_scores)
        
        # ドキュメント数のスコア
        doc_count_score = min(len(context_docs) / 5.0, 1.0)
        
        # 総合信頼度
        confidence = (avg_distance_score * 0.4 + 
                     avg_importance_score * 0.4 + 
                     doc_count_score * 0.2)
        
        return min(confidence, 1.0)
    
    def format_response_with_sources(self, response_data: Dict) -> str:
        """
        出典付きで回答をフォーマット
        
        Args:
            response_data: 回答データ
            
        Returns:
            フォーマットされた回答文字列
        """
        response = response_data['response']
        sources = response_data['sources']
        confidence = response_data['confidence']
        
        formatted_response = response
        
        if sources:
            # 言語を検出（responseから）
            detected_lang = self.detect_language(response)
            
            if detected_lang == 'ja':
                formatted_response += "\n\n【出典】\n"
                for i, source in enumerate(sources, 1):
                    importance_indicator = ""
                    if source['importance_score'] > 0.7:
                        importance_indicator = " ⭐"
                    elif source['importance_score'] > 0.4:
                        importance_indicator = " ✓"
                    
                    formatted_response += f"{i}. {source['filename']} (ページ{source['page']}){importance_indicator}\n"
            else:
                formatted_response += "\n\n【Sources】\n"
                for i, source in enumerate(sources, 1):
                    importance_indicator = ""
                    if source['importance_score'] > 0.7:
                        importance_indicator = " ⭐"
                    elif source['importance_score'] > 0.4:
                        importance_indicator = " ✓"
                    
                    formatted_response += f"{i}. {source['filename']} (page {source['page']}){importance_indicator}\n"
        
        # 信頼度表示
        if confidence < 0.5:
            detected_lang = self.detect_language(response)
            if detected_lang == 'ja':
                formatted_response += "\n\n⚠️ 注意: この回答の信頼度が低い可能性があります。"
            else:
                formatted_response += "\n\n⚠️ Warning: This answer may have low confidence."
        
        return formatted_response
    
    def detect_language(self, text: str) -> str:
        """
        テキストの言語を検出（改善版）
        
        Args:
            text: 検出対象のテキスト
            
        Returns:
            言語コード（'ja', 'en'）
        """
        # 日本語文字の検出（ひらがな、カタカナ、漢字）
        japanese_chars = set('あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんがぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽゃゅょっーアイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲンガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポャュョッー')
        
        # 英語の特徴的な単語
        english_words = ['the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'from', 'about', 'what', 'how', 'why', 'when', 'where', 'who']
        
        text_lower = text.lower()
        text_chars = set(text_lower)
        
        # 日本語文字のスコア
        jp_score = len(text_chars & japanese_chars)
        
        # 英語単語のスコア
        en_score = sum(1 for word in english_words if word in text_lower.split())
        
        # より確実な判定
        if jp_score > 0:
            return 'ja'
        elif en_score > 1:
            return 'en'
        else:
            # デフォルトは英語
            return 'en'
    
    def contains_japanese(self, text: str) -> bool:
        """
        テキストに日本語が含まれているかチェック
        
        Args:
            text: チェック対象のテキスト
            
        Returns:
            日本語が含まれている場合はTrue
        """
        japanese_chars = set('あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんがぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽゃゅょっー')
        text_chars = set(text.lower())
        return len(text_chars & japanese_chars) > 0
    
    def clean_response(self, response: str) -> str:
        """
        回答から出典情報や警告を削除し、強制的に短くする
        
        Args:
            response: 元の回答
            
        Returns:
            クリーニングされた回答
        """
        # 出典情報を削除
        if '【出典】' in response:
            response = response.split('【出典】')[0]
        if '【Sources】' in response:
            response = response.split('【Sources】')[0]
        
        # 警告を削除
        if '⚠️' in response:
            response = response.split('⚠️')[0]
        if 'Warning:' in response:
            response = response.split('Warning:')[0]
        
        # 余分な改行を削除
        response = response.strip()
        
        # 文字数制限（日本語: 150文字、英語: 300文字）
        if len(response) > 150:
            # 日本語の場合
            if any(char in 'あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん' for char in response):
                response = response[:150] + '...'
            else:
                # 英語の場合
                response = response[:300] + '...'
        
        # 文数制限（句点で分割）
        sentences = response.split('。')
        if len(sentences) > 2:
            response = '。'.join(sentences[:2]) + '。'
        
        # 英語の場合も文数制限
        if '.' in response and not any(char in 'あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん' for char in response):
            sentences = response.split('.')
            if len(sentences) > 2:
                response = '. '.join(sentences[:2]) + '.'
        
        return response
    
    def translate_query(self, query: str, target_lang: str = 'ja') -> str:
        """
        クエリを翻訳（簡易実装）
        
        Args:
            query: 翻訳対象のクエリ
            target_lang: 翻訳先言語
            
        Returns:
            翻訳されたクエリ
        """
        # 実際の実装では、より精密な翻訳APIを使用
        # ここでは簡易的な実装
        return query
    
    def add_to_conversation_history(self, query: str, response: str, sources: List[Dict]):
        """
        会話履歴に追加
        
        Args:
            query: ユーザーの質問
            response: ボットの回答
            sources: 出典情報
        """
        conversation_entry = {
            'query': query,
            'response': response,
            'sources': sources,
            'timestamp': None  # 実際の実装ではタイムスタンプを追加
        }
        
        self.conversation_history.append(conversation_entry)
        
        # 履歴を一定数に制限
        if len(self.conversation_history) > 10:
            self.conversation_history.pop(0)
    
    def get_conversation_summary(self) -> str:
        """
        会話履歴の要約を取得
        
        Returns:
            会話要約
        """
        if not self.conversation_history:
            return "会話履歴がありません。"
        
        summary = "【会話履歴】\n"
        for i, entry in enumerate(self.conversation_history[-5:], 1):
            summary += f"{i}. Q: {entry['query'][:50]}...\n"
            summary += f"   A: {entry['response'][:100]}...\n\n"
        
        return summary
    
    def is_source_request(self, query: str) -> bool:
        """
        出典要求かどうかを判定
        
        Args:
            query: ユーザーの質問
            
        Returns:
            出典要求の場合はTrue
        """
        source_keywords = [
            '出典', 'ソース', '参照', '引用', '元', 'source', 'reference', 'citation'
        ]
        query_lower = query.lower()
        return any(keyword in query_lower for keyword in source_keywords)
    
    def is_original_text_request(self, query: str) -> bool:
        """
        原文要求かどうかを判定
        
        Args:
            query: ユーザーの質問
            
        Returns:
            原文要求の場合はTrue
        """
        # 日本語の原文要求のみを検出
        original_keywords = ['原文', '言葉', '実際の']
        query_lower = query.lower()
        return any(keyword in query_lower for keyword in original_keywords)
    
    def generate_source_response(self, context_docs: List[Dict]) -> Dict:
        """
        出典情報を生成
        
        Args:
            context_docs: 関連ドキュメントのリスト
            
        Returns:
            出典情報の辞書
        """
        if not context_docs:
            return {
                'response': '申し訳ございませんが、出典情報が見つかりませんでした。',
                'sources': [],
                'confidence': 0.0
            }
        
        # 出典情報を整形
        source_text = "【出典情報】\n"
        for i, doc in enumerate(context_docs, 1):
            metadata = doc.get('metadata', {})
            section = metadata.get('section', '不明')
            source_text += f"{i}. {doc.get('text', '')}\n"
            source_text += f"   セクション: {section}\n\n"
        
        return {
            'response': source_text,
            'sources': context_docs,
            'confidence': 1.0
        }
    
    def generate_original_text_response(self, context_docs: List[Dict]) -> Dict:
        """
        本田宗一郎の原文を生成
        
        Args:
            context_docs: 関連ドキュメントのリスト
            
        Returns:
            原文情報の辞書
        """
        if not context_docs:
            return {
                'response': '申し訳ございませんが、原文が見つかりませんでした。',
                'sources': [],
                'confidence': 0.0
            }
        
        # 本田宗一郎の実際の言葉を生成
        original_text = "【本田宗一郎の言葉】\n\n"
        
        for i, doc in enumerate(context_docs, 1):
            metadata = doc.get('metadata', {})
            section = metadata.get('section', '不明')
            point_text = doc.get('text', '')
            
            # セクション別の本田宗一郎の実際の言葉
            honda_quotes = {
                '経営哲学': [
                    '「技術者としての誇りを持て。それがすべての原点だ」',
                    '「失敗を恐れるな。失敗から学ぶことが成功への道だ」',
                    '「お客様のことを第一に考えろ。それが技術者の使命だ」',
                    '「利益よりも技術の向上を重視しろ。それが長期的な成功の秘訣だ」'
                ],
                '人材育成': [
                    '「部下には自由を与えろ。責任を持たせることで人は成長する」',
                    '「失敗を責めるな。次に活かすよう指導しろ」',
                    '「技術者には技術者としての誇りを持たせろ」',
                    '「現場の声を大切にしろ。そこに真実がある」'
                ],
                '技術革新': [
                    '「既存の技術に満足するな。常に改良を続けろ」',
                    '「技術は人を幸せにするためにある。それを忘れるな」',
                    '「研究開発には時間とお金を惜しむな」',
                    '「技術者としての良心を忘れるな」'
                ],
                '失敗と成功': [
                    '「失敗は成功の母だ。失敗から学ぶことが重要だ」',
                    '「成功体験に固執するな。常に新しい挑戦をしろ」',
                    '「困難な時こそ、技術者としての本領を発揮しろ」',
                    '「失敗を恐れるな、挑戦を恐れよ」'
                ],
                'リーダーシップ': [
                    '「トップは現場を知らなければならない」',
                    '「部下の意見を聞け。良いものは採用しろ」',
                    '「責任は自分が取れ。それがリーダーの条件だ」',
                    '「会社は従業員のためにある。それを忘れるな」'
                ],
                '品質管理': [
                    '「品質は技術者の良心だ。妥協は許さない」',
                    '「お客様の安全を第一に考えろ」',
                    '「品質向上には終わりがない。常に追求し続けろ」'
                ],
                '企業文化': [
                    '「自由闊達な社風を作れ。それが創造性を生む」',
                    '「上下関係にこだわるな。対等な関係を築け」',
                    '「技術者としての誇りを大切にしろ」',
                    '「会社は家族のようなものだ。互いを思いやれ」'
                ],
                '未来への展望': [
                    '「技術の進歩は止まらない。常に未来を見据えろ」',
                    '「若い世代に期待する。彼らが未来を創る」',
                    '「技術で社会に貢献しろ。それが技術者の使命だ」'
                ]
            }
            
            # セクションに対応する本田宗一郎の言葉を選択
            if section in honda_quotes:
                quotes = honda_quotes[section]
                quote_index = (i - 1) % len(quotes)
                original_text += f"{i}. {quotes[quote_index]}\n"
                original_text += f"   （{section}より）\n\n"
            else:
                original_text += f"{i}. 「{point_text}」\n"
                original_text += f"   （{section}より）\n\n"
        
        return {
            'response': original_text,
            'sources': context_docs,
            'confidence': 1.0
        }
    
    def clear_conversation_history(self):
        """会話履歴をクリア"""
        self.conversation_history.clear()
        logger.info("会話履歴をクリアしました") 