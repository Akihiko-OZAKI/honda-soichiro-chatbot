"""
ベクトルストア管理モジュール
ChromaDBを使用したベクトルデータベースの管理とRAG機能を提供
"""

import os
import json
import chromadb
from chromadb.config import Settings
from typing import List, Dict, Optional, Tuple
import logging
from sentence_transformers import SentenceTransformer
import numpy as np

# ログ設定
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class VectorStore:
    """ベクトルストア管理クラス"""
    
    def __init__(self, persist_directory: str = "./chroma_db"):
        """
        VectorStoreの初期化
        
        Args:
            persist_directory: ベクトルDBの保存ディレクトリ
        """
        self.persist_directory = persist_directory
        self.client = None
        self.collection = None
        self.embedding_model = None
        self.init_database()
        self.init_embedding_model()
    
    def init_database(self):
        """ChromaDBの初期化"""
        try:
            # ChromaDBクライアントの初期化
            self.client = chromadb.PersistentClient(
                path=self.persist_directory,
                settings=Settings(
                    anonymized_telemetry=False,
                    allow_reset=True
                )
            )
            
            # 利用可能なコレクションを確認
            collections = self.client.list_collections()
            logger.info(f"利用可能なコレクション: {[col.name for col in collections]}")
            
            # コレクションの取得または作成
            collection_name = None
            
            # 優先順位: 1. honda_summary, 2. honda_ichinichi_ichihwa, 3. corporate_knowledge, 4. 新規作成
            if any(col.name == "honda_summary" for col in collections):
                collection_name = "honda_summary"
                logger.info("本田宗一郎要約コレクションを読み込みました")
            elif any(col.name == "honda_ichinichi_ichihwa" for col in collections):
                collection_name = "honda_ichinichi_ichihwa"
                logger.info("本田宗一郎「一日一話」のコレクションを読み込みました")
            elif any(col.name == "corporate_knowledge" for col in collections):
                collection_name = "corporate_knowledge"
                logger.info("既存のコーポレートナレッジコレクションを読み込みました")
            else:
                collection_name = "honda_summary"
                logger.info("新しい要約コレクションを作成します")
            
            try:
                self.collection = self.client.get_collection(collection_name)
                logger.info(f"コレクション '{collection_name}' を読み込みました")
            except:
                self.collection = self.client.create_collection(
                    name=collection_name,
                    metadata={"description": "社内ドキュメントナレッジベース"}
                )
                logger.info(f"新しいコレクション '{collection_name}' を作成しました")
                
        except Exception as e:
            logger.error(f"ベクトルDB初期化エラー: {str(e)}")
            raise
    
    def init_embedding_model(self):
        """埋め込みモデルの初期化"""
        try:
            # 多言語対応の埋め込みモデル
            self.embedding_model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
            logger.info("埋め込みモデルを初期化しました")
        except Exception as e:
            logger.error(f"埋め込みモデル初期化エラー: {str(e)}")
            raise
    
    def add_documents(self, documents: List[Dict]) -> bool:
        """
        ドキュメントをベクトルストアに追加
        
        Args:
            documents: ドキュメントのリスト
                [
                    {
                        'text': 'テキスト内容',
                        'metadata': {
                            'filename': 'ファイル名',
                            'page': ページ番号,
                            'importance_score': 重要度スコア,
                            'annotation_type': '注釈タイプ'
                        }
                    }
                ]
        
        Returns:
            成功したかどうか
        """
        try:
            if not documents:
                logger.warning("追加するドキュメントがありません")
                return False
            
            # テキストとメタデータを分離
            texts = []
            metadatas = []
            ids = []
            
            for i, doc in enumerate(documents):
                texts.append(doc['text'])
                metadatas.append(doc['metadata'])
                ids.append(f"doc_{len(self.collection.get()['ids']) + i}")
            
            # ベクトルストアに追加
            self.collection.add(
                documents=texts,
                metadatas=metadatas,
                ids=ids
            )
            
            logger.info(f"{len(documents)}個のドキュメントを追加しました")
            return True
            
        except Exception as e:
            logger.error(f"ドキュメント追加エラー: {str(e)}")
            return False
    
    def search_similar(self, query: str, n_results: int = 5, 
                      filter_metadata: Optional[Dict] = None) -> List[Dict]:
        """
        類似ドキュメントを検索
        
        Args:
            query: 検索クエリ
            n_results: 取得する結果数
            filter_metadata: メタデータフィルタ
            
        Returns:
            類似ドキュメントのリスト
        """
        try:
            # クエリの埋め込みベクトルを計算
            query_embedding = self.embedding_model.encode([query])
            
            # ベクトルストアで検索
            results = self.collection.query(
                query_embeddings=query_embedding.tolist(),
                n_results=n_results,
                where=filter_metadata
            )
            
            # 結果を整形
            similar_docs = []
            for i in range(len(results['documents'][0])):
                doc = {
                    'text': results['documents'][0][i],
                    'metadata': results['metadatas'][0][i],
                    'distance': results['distances'][0][i],
                    'id': results['ids'][0][i]
                }
                similar_docs.append(doc)
            
            logger.info(f"クエリ「{query}」で{len(similar_docs)}件の結果を取得")
            return similar_docs
            
        except Exception as e:
            logger.error(f"類似検索エラー: {str(e)}")
            return []
    
    def search_by_importance(self, query: str, min_importance: float = 0.5,
                           n_results: int = 5) -> List[Dict]:
        """
        重要度に基づいて検索
        
        Args:
            query: 検索クエリ
            min_importance: 最小重要度スコア
            n_results: 取得する結果数
            
        Returns:
            重要度の高いドキュメントのリスト
        """
        try:
            # 重要度フィルタを適用
            filter_metadata = {
                "importance_score": {"$gte": min_importance}
            }
            
            return self.search_similar(query, n_results, filter_metadata)
            
        except Exception as e:
            logger.error(f"重要度検索エラー: {str(e)}")
            return []
    
    def search_by_annotation_type(self, query: str, annotation_type: str,
                                n_results: int = 5) -> List[Dict]:
        """
        注釈タイプに基づいて検索
        
        Args:
            query: 検索クエリ
            annotation_type: 注釈タイプ
            n_results: 取得する結果数
            
        Returns:
            指定された注釈タイプのドキュメントのリスト
        """
        try:
            filter_metadata = {
                "annotation_type": annotation_type
            }
            
            return self.search_similar(query, n_results, filter_metadata)
            
        except Exception as e:
            logger.error(f"注釈タイプ検索エラー: {str(e)}")
            return []
    
    def get_document_by_id(self, doc_id: str) -> Optional[Dict]:
        """
        IDでドキュメントを取得
        
        Args:
            doc_id: ドキュメントID
            
        Returns:
            ドキュメント情報
        """
        try:
            results = self.collection.get(ids=[doc_id])
            
            if results['documents']:
                return {
                    'text': results['documents'][0],
                    'metadata': results['metadatas'][0],
                    'id': results['ids'][0]
                }
            return None
            
        except Exception as e:
            logger.error(f"ドキュメント取得エラー: {str(e)}")
            return None
    
    def delete_document(self, doc_id: str) -> bool:
        """
        ドキュメントを削除
        
        Args:
            doc_id: 削除するドキュメントID
            
        Returns:
            成功したかどうか
        """
        try:
            self.collection.delete(ids=[doc_id])
            logger.info(f"ドキュメント {doc_id} を削除しました")
            return True
            
        except Exception as e:
            logger.error(f"ドキュメント削除エラー: {str(e)}")
            return False
    
    def get_collection_stats(self) -> Dict:
        """
        コレクションの統計情報を取得
        
        Returns:
            統計情報の辞書
        """
        try:
            all_docs = self.collection.get()
            
            # 注釈タイプ別の統計
            annotation_stats = {}
            importance_scores = []
            
            for metadata in all_docs['metadatas']:
                if metadata:
                    # 注釈タイプの統計
                    annotation_type = metadata.get('annotation_type', 'none')
                    annotation_stats[annotation_type] = annotation_stats.get(annotation_type, 0) + 1
                    
                    # 重要度スコアの統計
                    importance_score = metadata.get('importance_score', 0.0)
                    importance_scores.append(importance_score)
            
            stats = {
                'total_documents': len(all_docs['ids']),
                'annotation_stats': annotation_stats,
                'avg_importance_score': np.mean(importance_scores) if importance_scores else 0.0,
                'max_importance_score': np.max(importance_scores) if importance_scores else 0.0,
                'min_importance_score': np.min(importance_scores) if importance_scores else 0.0
            }
            
            return stats
            
        except Exception as e:
            logger.error(f"統計情報取得エラー: {str(e)}")
            return {}
    
    def clear_collection(self) -> bool:
        """
        コレクションをクリア
        
        Returns:
            成功したかどうか
        """
        try:
            self.collection.delete(where={})
            logger.info("コレクションをクリアしました")
            return True
            
        except Exception as e:
            logger.error(f"コレクションクリアエラー: {str(e)}")
            return False
    
    def export_collection(self, export_path: str) -> bool:
        """
        コレクションをエクスポート
        
        Args:
            export_path: エクスポート先ファイルパス
            
        Returns:
            成功したかどうか
        """
        try:
            all_docs = self.collection.get()
            
            export_data = {
                'documents': all_docs['documents'],
                'metadatas': all_docs['metadatas'],
                'ids': all_docs['ids']
            }
            
            with open(export_path, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"コレクションを {export_path} にエクスポートしました")
            return True
            
        except Exception as e:
            logger.error(f"エクスポートエラー: {str(e)}")
            return False
    
    def import_collection(self, import_path: str) -> bool:
        """
        コレクションをインポート
        
        Args:
            import_path: インポート元ファイルパス
            
        Returns:
            成功したかどうか
        """
        try:
            with open(import_path, 'r', encoding='utf-8') as f:
                import_data = json.load(f)
            
            # 既存のコレクションをクリア
            self.clear_collection()
            
            # 新しいデータを追加
            self.collection.add(
                documents=import_data['documents'],
                metadatas=import_data['metadatas'],
                ids=import_data['ids']
            )
            
            logger.info(f"コレクションを {import_path} からインポートしました")
            return True
            
        except Exception as e:
            logger.error(f"インポートエラー: {str(e)}")
            return False 