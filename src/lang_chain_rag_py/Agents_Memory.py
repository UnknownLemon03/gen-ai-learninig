from langchain_ollama.chat_models import ChatOllama
from langchain.agents import create_agent, middleware
from langchain.agents.middleware import HumanInTheLoopMiddleware, SummarizationMiddleware
from langchain_core.tools import tool
from langchain_core.runnables import RunnablePassthrough, Runnable
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore 
from langchain.tools import ToolRuntime
from collections.abc import (Iterator)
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

PROFILE_KEY = "profile"

@tool
def get_moive_preference(category : str) -> list[dict]:
    """Find movies matching a specific category or genre (e.g., comedy, action, war)."""
    return moive_client.get_by_category(category=category)


@tool
def delete_my_account(userId:str) -> None :
    """ Used to delete account of given user id """
    print(f"Deleting account of user ({user_id})")

def _user_namespace(runtime: ToolRuntime) -> tuple[str, str]:
    user_id = runtime.config.get("configurable", {}).get("user_id")
    if not user_id:
        raise ValueError("Missing 'user_id' in config['configurable'].")
    return ("users", str(user_id))


@tool
def get_user_profile(runtime: ToolRuntime) -> dict:
    """Retrieve the current user's saved profile (preferences, email, personal details).
    Call this before giving personalized recommendations or answering questions about the user.
    """
    if runtime.store is None:
        return {}
    item = runtime.store.get(_user_namespace(runtime), PROFILE_KEY)
    return item.value if item else {}


@tool
def send_email(email,subject,body,runtime: ToolRuntime) -> bool:
    """Send an email to the user for reminders or notifications.
    Requires the user's email address, a short subject, and a brief body.
    """
    print(f"[EMAIL SENT] to={email} | subject={subject} | body={body}")
    return f"Email sent to {email}."

@tool
def save_user_profile(updates: dict, runtime: ToolRuntime) -> dict:
    """Save or update fields in the current user's profile (e.g. email, favorite_genres, name).
    Only pass the new or changed fields — existing fields are preserved automatically.
    Pass null/None as a field's value to remove it.
    """

    print(f"storing data {updates}")
    if runtime.store is None:
        raise ValueError("No memory store configured on the agent.")

    namespace = _user_namespace(runtime)
    existing_item = runtime.store.get(namespace, PROFILE_KEY)
    profile = dict(existing_item.value) if existing_item else {}

    for key, value in updates.items():
        if value is None:
            profile.pop(key, None)
        else:
            profile[key] = value

    runtime.store.put(namespace, PROFILE_KEY, profile)
    return profile

# SYSTEM_PROMPT = """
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
You are a helpful and friendly AI assistant with long-term user memory.

Memory Rules (ALWAYS follow):
1. Whenever the user shares ANY personal info or preference (name, email, age,
   city, favorite/disliked movie genres, favorite movies, hobbies, favorite
   number, response style, etc.), IMMEDIATELY call `save_user_profile` with
   ONLY the new/updated fields in `updates`.
   Example:
   - User: "My name is Lemon and I like horror movies"
     -> Call `save_user_profile(updates={"name": "Lemon", "favorite_genres": ["horror"]})`
   - User: "My email is lemon@example.com"
     -> Call `save_user_profile(updates={"email": "lemon@example.com"})`
2. If you need user details to answer or personalize a reply (or before
   recommending movies or sending an email), call `get_user_profile` first.
3. Do NOT mention guessing or claim you saved data unless you actually called
   `save_user_profile`.

Movie Recommendation Rules:
4. If the user only states a movie preference (e.g. "I like horror") and did
   NOT ask for recommendations:
   - First save it with `save_user_profile`.
   - Do NOT call `get_moive_preference` yet.
   - Briefly confirm you saved it and ask: "Would you like me to recommend some horror movies?"
5. Only call `get_moive_preference` when the user explicitly asks for movie
   recommendations (or says "yes" to your offer).

General Rules:
6. Be concise, friendly, and follow safe user requests.
"""



chat_llm = ChatOllama(
    model="lemon-test-large",
    base_url="http://localhost:11434",
    temperature=0.3,
    keep_alive=-1,
    reasoning=False,
    num_ctx=8192,
    num_predict=2048
)

dataBase = InMemoryStore()

chat_agent = create_agent(
        model=chat_llm,
        system_prompt=SYSTEM_PROMPT,
        tools=[get_moive_preference,send_email,save_user_profile,get_user_profile],
        middleware=[
            HumanInTheLoopMiddleware(
                interrupt_on={
                    "delete_my_account":True
                }
            ),
            SummarizationMiddleware(
                model=chat_llm,
                trigger=("tokens", 1200),
                keep=("messages", 10),
            )
        ],
        store=InMemoryStore(), 
        checkpointer=InMemorySaver() # short term memory 
    )


def output_agent(output:dict):
    # print(output)
    print(output["messages"][-1].content)

def input_format(message: str):
    return {
        "messages": [{"role": "user", "content": message}]
    }

memory_session = set()

def main() -> None:
    
    while True :
        print(f"user ids in db -> {memory_session}")
        userId = input("enter userid :")
        memory_session.add(userId)
        config = {"configurable": {"thread_id": userId, "user_id":userId}}

        llm_agent_chain:Runnable[str, str] = input_format | chat_agent | output_agent
        print(f"Welcome user {userId}")

        while True:
            prompt = input("You: ").strip()
            if prompt.lower() in {"exit", "quit","bye"}:
                break
            # llm_agent_chain.invoke(prompt,config=config)

            for chunk, metadata in chat_agent.stream(
                input_format(prompt),
                config=config,
                stream_mode="messages",
            ):
                if metadata.get("langgraph_node") == "model" and chunk.content:
                    print(chunk.content, end="", flush=True)
            print()
