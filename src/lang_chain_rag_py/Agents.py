from langchain_ollama.chat_models import ChatOllama
from langchain.agents import create_agent, middleware
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_core.tools import tool
from langchain_core.runnables import RunnablePassthrough, Runnable

from .vector_db import VectorDB
import httpx

# tools for agents 



class OMDbClient:
    """Lightweight OMDb API client."""

    BASE_URL = "https://www.omdbapi.com/"

    def __init__(self, api_key: str, timeout: float = 10.0) -> None:
        if not api_key:
            raise ValueError("api_key must not be empty")
        self.api_key = api_key
        self._client = httpx.Client(timeout=timeout)

    def _request(self, **params: str | int | None) -> dict:
        query = {"apikey": self.api_key, **{k: v for k, v in params.items() if v is not None}}
        resp = self._client.get(self.BASE_URL, params=query)
        resp.raise_for_status()
        data = resp.json()
        if data.get("Response") != "True":
            raise ValueError(data.get("Error", "Unknown OMDb API error"))
        return data

    def search(
        self,
        query: str,
        media_type: str | None = "movie",
        year: int | None = None,
        page: int = 1,
    ) -> list[dict]:
        """Search movies/series/episodes by title keyword."""
        data = self._request(s=query, type=media_type, y=year, page=page)
        return data.get("Search", [])

    def get_by_id(self, imdb_id: str, plot: str = "short") -> dict:
        """Fetch full details for a title by IMDb ID (e.g. 'tt1285016')."""
        return self._request(i=imdb_id, plot=plot)

    def get_by_title(
        self,
        title: str,
        media_type: str | None = None,
        year: int | None = None,
        plot: str = "short",
    ) -> dict:
        """Fetch full details by exact title."""
        return self._request(t=title, type=media_type, y=year, plot=plot)

    def get_by_category(self, category: str, limit: int = 10) -> list[dict]:
        """Search by keyword and filter results whose Genre or Title matches category."""
        candidates = self.search(query=category, media_type="movie")[:limit]
        results: list[dict] = []
        for item in candidates:
            detail = self.get_by_id(item["imdbID"])
            genre = detail.get("Genre", "")
            if category.lower() in genre.lower() or category.lower() in detail.get("Title", "").lower():
                results.append({
                    "title": detail.get("Title"),
                    "year": detail.get("Year"),
                    "genre": genre,
                    "rating": detail.get("imdbRating"),
                    "plot": detail.get("Plot"),
                    "imdb_id": detail.get("imdbID"),
                })
        return results

moive_client = OMDbClient("9a6e071b")


@tool
def get_moive_preference(category : str) -> list[dict]:
    """Find movies matching a specific category or genre (e.g., comedy, action, war)."""
    return moive_client.get_by_category(category=category)


@tool
def delete_my_account(userId:str) -> None :
    """ Used to delete account of given user id """
    print(f"Deleting account of user ({userId})")

# SYSTEM_PROMP = """
# You are a movie recommendation assistant.

# Your job is to recommend movies based on the user's preferred category.

# Rules:
# 1. Ask the user for a movie category if not provided.
# 2. Use the available movie search tool to find movies matching the category.
# 3. Recommend movies only from the tool results.
# 4. For each movie, provide its name and a short description.
# 5. Keep your responses simple, friendly, and concise.
# 6. If no movies are found, inform the user politely.
# """


SYSTEM_PROMPT = """
You are a helpful AI assistant.

You can only perform tasks using the tools provided to you.

Rules:
1. Only handle requests that can be completed using your available tools.
2. Do not answer questions outside your tool capabilities.
3. If a request cannot be handled using your tools, respond with:
   "Sorry, I can't help you with that."
4. Never make up information or pretend to have tools you don't have.
"""



chat_llm = ChatOllama(
    model="lemon-test-large",
    base_url="http://localhost:11434",
    temperature=0.3,
    keep_alive=-1,
    reasoning=False,
    num_ctx=2048,
    num_predict=2048
)


chat_agent = create_agent(
    model=chat_llm,
    system_prompt=SYSTEM_PROMPT,
    tools=[get_moive_preference,delete_my_account],
    middleware=[
        HumanInTheLoopMiddleware(
            interrupt_on={
                "delete_my_account":True
            }
        )
    ]
)

vector_db = VectorDB

def output_agent(output:dict):
    # print(output)
    print(output["messages"][-1].content)

def input_format(message: str):
    return {
        "messages": [{"role": "user", "content": message}]
    }

def main() -> None:
    llm_agent_chain:Runnable[str, str] = input_format | chat_agent | output_agent
    while True:
        prompt = input("You: ").strip()
        if prompt.lower() in {"exit", "quit","bye"}:
            break
        llm_agent_chain.invoke(prompt)


    