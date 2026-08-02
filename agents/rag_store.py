from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import HuggingFaceEmbeddings

_embeddings = None


def _get_embeddings() -> HuggingFaceEmbeddings:
    global _embeddings
    if _embeddings is None:
        # 首次调用会自动下载模型（~90MB），之后本地缓存
        _embeddings = HuggingFaceEmbeddings(
            model_name="sentence-transformers/all-MiniLM-L6-v2"
        )
    return _embeddings


def build_vectorstore(text: str) -> FAISS:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n\n", "\n", "。", "；", " ", ""],
    )
    chunks = splitter.split_text(text)
    return FAISS.from_texts(chunks, _get_embeddings())


def retrieve_chunks(store: FAISS, query: str, k: int = 8) -> str:
    docs = store.similarity_search(query, k=k)
    return "\n\n".join(d.page_content for d in docs)
