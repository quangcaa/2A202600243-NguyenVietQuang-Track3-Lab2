# Python FAQ — Domain Knowledge for Semantic Memory

## What is async/await in Python?
`async/await` is Python's syntax for writing asynchronous code. `async def` defines a coroutine function, and `await` pauses execution until the awaited coroutine completes. This allows non-blocking I/O operations. Use `asyncio.run()` to execute the main coroutine. Common pitfalls include forgetting to `await` a coroutine (which returns a coroutine object instead of the result) and mixing sync/async code incorrectly.

## What are Python decorators?
Decorators are functions that modify the behavior of other functions. They use the `@decorator` syntax. A decorator takes a function as input and returns a modified function. Common uses include logging, authentication, caching (`@functools.lru_cache`), and timing. You can stack multiple decorators, and they are applied bottom-to-top.

## How does Python garbage collection work?
Python uses reference counting as its primary garbage collection mechanism. Each object has a reference count, and when it drops to zero, the object is deallocated. Python also has a cyclic garbage collector for detecting reference cycles. You can tune GC behavior with the `gc` module. `gc.collect()` forces a collection cycle.

## What is the GIL (Global Interpreter Lock)?
The GIL is a mutex in CPython that allows only one thread to execute Python bytecodes at a time. This means CPU-bound multi-threaded programs don't get true parallelism. Workarounds: use `multiprocessing` for CPU-bound tasks, `threading` for I/O-bound tasks, or alternative interpreters like PyPy. Python 3.13+ has experimental free-threading support.

## What are Python type hints?
Type hints (PEP 484) allow you to annotate function parameters and return values with types. They don't enforce types at runtime but enable static analysis tools like `mypy`. Common types: `int`, `str`, `list[int]`, `dict[str, Any]`, `Optional[str]`, `Union[int, str]`. Use `from __future__ import annotations` for forward references.

## How to handle errors in Python?
Use `try/except/else/finally` blocks. `try` contains code that might raise an exception. `except ExceptionType as e` catches specific exceptions. `else` runs if no exception occurred. `finally` always runs (cleanup). Best practices: catch specific exceptions, use custom exception classes, and avoid bare `except:` clauses.

## What is a Python virtual environment?
A virtual environment is an isolated Python environment with its own packages. Create with `python -m venv .venv`, activate with `.venv/Scripts/activate` (Windows) or `source .venv/bin/activate` (Unix). Use `pip install -r requirements.txt` to install dependencies. Tools like `poetry` and `uv` provide enhanced dependency management.

## Docker basics for Python developers
Docker containers package your app with all dependencies. Key concepts: `Dockerfile` (build instructions), `docker-compose.yml` (multi-container setups), images (blueprints), containers (running instances). Common commands: `docker build`, `docker run`, `docker-compose up`. When debugging network issues between containers, use service names (not localhost) for inter-container communication.
