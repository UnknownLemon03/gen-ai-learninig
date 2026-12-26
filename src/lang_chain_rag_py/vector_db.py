from langchain_chroma import Chroma
from langchain_core.embeddings import embeddings
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

class VectorDB:

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=80,
    )
    
    db:Chroma

    def __init__(self,collection:str,embedding_model:embeddings):
        self.db = Chroma(
            collection_name=collection,
            persist_directory="",
            embedding_function=embedding_model
        )

    def save(self,data:list[Document]):
        self.db.add_documents(data)


    def find(self,query:str) -> list[Document]:
        return self.db.similarity_search(
            query=query,
            k=10,
        )

    def findByFilter(self,query:str,filter:dict[str:str]):
        return self.db.similarity_search(
            k=10,
            filter=filter,
            query=query
        )


    def saveMdFile(data:str, fileName:str):
        # make chunks 

        data:list[Document]

        pass