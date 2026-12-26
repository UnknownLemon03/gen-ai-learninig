from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings 
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter,RecursiveCharacterTextSplitter
from pathlib import Path
import hashlib

class MDVectorDB:
    headers_to_split_on = [
        ("#", "Header 1"),
        ("##", "Header 2"),
        ("###", "Header 3"),
    ]

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200
    )

    md_splitter:MarkdownHeaderTextSplitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=headers_to_split_on,
        strip_headers=False,

    )
    
    db:Chroma

    def __init__(
        self,
        collection: str,
        embedding_model: Embeddings,  # CHANGED: use Embeddings type
        persist_dir: str = "./chroma_db",  # CHANGED: added non-empty default persist directory
    ) -> None:
        self.db = Chroma(
            collection_name=collection,
            persist_directory=persist_dir,
            embedding_function=embedding_model
        )



    def find(self,query:str,k=10) -> list[Document]:
        return self.db.similarity_search(
            query=query,
            k=k,
        )

    def findByFilter(self,query:str,filter:dict[str,str]):
        return self.db.similarity_search(
            k=10,
            filter=filter,
            query=query
        )


    def generateChunkId(self,data:Document, fileName : str, index : int) -> str :
        raw:str = f"{fileName}::{index}::{data.page_content}"
        return self.hash(raw)

    def formatForSave(self,rawPath:str)-> list[tuple[str,Document]]:
        # load pdf 
        md_path = Path(rawPath)
        
        if not md_path.exists():
            raise FileNotFoundError(f"File not found: {md_path.resolve()}")
        
        raw_text = md_path.read_text(encoding="utf-8")

        
        documents = self.md_splitter.split_text(raw_text) # split text 

        documents = self.text_splitter.split_documents(documents) # further split text

        source_hash = self.hash(md_path.name)

        for doc in documents:
            doc.metadata["source"] = source_hash

        return [
            (
                self.generateChunkId(documents[i],md_path.name,i),
                documents[i]
            )
            for i in range(len(documents))
        ]


    def save(self,rawPath:str):
        data = self.formatForSave(rawPath)

        documents = [chunk for _,chunk in data]
        
        ids = [id for id,_ in data]

        self.db.add_documents(
            documents=documents,
            ids=ids,
        )


    def update(self,rawPath:str):
        fileName:str = Path(rawPath).name

        newData = self.formatForSave(rawPath)

        oldData = self.db._collection.get(where={
            "source":self.hash(fileName)
        })

        newIds = set([chunk_id for chunk_id, _ in newData])
        oldIds = set(oldData["ids"])
       

        deleteIds = list(oldIds - newIds) 

        # delete unwanted ids 
        if deleteIds:
            self.db.delete(ids=deleteIds)

        self.db.add_documents(
            documents=[ doc for _,doc in newData ],
            ids=[ id for id,_ in newData ]
        )


    def hash(self,data:str):
        return hashlib.sha256(data.encode("utf-8")).hexdigest()
