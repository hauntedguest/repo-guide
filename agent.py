from dotenv import load_dotenv
from google import genai
from google.genai import types
from tools import list_files, read_file , search_code, get_repo_info, read_ok

load_dotenv()
client = genai.Client()
MODEL = "gemini-3.5-flash-lite"
MAX_STEPS = 10
TOOLS = {"list_files": list_files, "read_file": read_file, "search_code": search_code, "get_repo_info": get_repo_info}  # name -> real function

config = types.GenerateContentConfig(
    system_instruction=(
        "You are a code exploration agent. Use the tools to look inside the repo "
        "before answering. Only state facts you saw in files, and name the file "
        "each fact came from.You have at most 10 tool steps, so search smartly and answer before you run out."
    ),
    tools=[list_files, read_file, search_code, get_repo_info],  # the SDK turns your docstrings into tool descriptions
    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
)
final_config = types.GenerateContentConfig(
    system_instruction=config.system_instruction,
    tools=config.tools,
    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    tool_config=types.ToolConfig(
        function_calling_config=types.FunctionCallingConfig(mode="NONE")
    ),
)

import time
from google.genai import errors

def call_model(contents, cfg=config):
    """Call Gemini. Retry on rate limits (429) and server overload (5xx)."""
    for attempt in range(4):
        try:
            return client.models.generate_content(model=MODEL, contents=contents, config=cfg)
        except errors.ClientError as e:
            if e.code != 429:
                raise           # other 4xx = our bug, crash so we see it
            wait = 60           # free tier resets each minute
        except errors.ServerError:
            wait = 5 * 2 ** attempt   # 5, 10, 20, 40 seconds
        print(f"Model busy or rate limited, waiting {wait}s (attempt {attempt + 1}/4)...")
        time.sleep(wait)
    raise RuntimeError("Model still unavailable after 4 tries")


def format_answer(contents, schema) -> str:
    """One last call that sees the whole exploration and must return `schema`-shaped JSON."""
    ask = types.Content(role="user", parts=[types.Part(
        text="Now write the final answer as JSON, using only what you read above.")])
    cfg = types.GenerateContentConfig(
        system_instruction=config.system_instruction,
        response_mime_type="application/json",
        response_schema=schema,
    )
    return call_model(contents + [ask], cfg).text or ""


def run_agent(repo: str, question: str, on_step=None, schema=None) -> tuple[str, set[str]]:
    read_paths = set()
    contents = [types.Content(role="user", parts=[types.Part(text=f"Repo: {repo}\nQuestion: {question}")])]

    for step in range(1, MAX_STEPS + 1):
        response = call_model(contents)
        if not response.candidates or response.candidates[0].content is None:
            return "Stopped: the model returned no answer (possibly blocked)." , read_paths
        contents.append(response.candidates[0].content)  # remember what the model said
        if not response.function_calls:  # no tool requested = final answer
            if schema:
                return format_answer(contents, schema), read_paths
            return response.text or "" , read_paths

        parts = []
        for call in response.function_calls:
            name = call.name or ""   # SDK types these as optional; default them
            args = call.args or {}
            print(f"Step {step}: {name}({args})")
            # TODO 1: find the real function in TOOLS using call.name,
            #         and run it with the model's arguments: call.args is a dict
            #         (hint: func(**call.args))
            func = TOOLS.get(name)
            if func:
                try:
                    result = func(**args)
                except Exception as e:
                    result = f"Error calling {name}: {e}. Check the tool's arguments and try again."
                print(f"Result: {result}"[:200])
            else:
                result = f"Error: no tool named {name}. Available tools: list_files, read_file, search_code, get_repo_info"
                print(result)

            if on_step: 
                on_step(name, args, result)

            if name == "read_file" and "path" in args and args["path"] not in read_paths and read_ok(result):
                read_paths.add(args["path"])
                print(f"Read paths so far: {read_paths}")

            # TODO 2: wrap the result and add it to parts:
            #         types.Part.from_function_response(
            #             name=call.name, response={"result": result}, id=call.id)
            parts.append(types.Part.from_function_response(
                name=name, response={"result": result}, id=call.id
            ))

        if step == MAX_STEPS:
            parts.append(types.Part(text="You are out of steps. Answer now using only what you have read."))

        contents.append(types.Content(role="user", parts=parts))  # send results back

    if schema:
        return format_answer(contents, schema), read_paths
    response = call_model(contents, final_config)
    return response.text or "" , read_paths

if __name__ == "__main__":
    answer, paths = run_agent("pallets/flask", "Where is URL routing implemented, and how does it work?")
    print(answer)
    print("Read paths:", paths)