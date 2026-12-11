from dotenv import load_dotenv
from google import genai
from google.genai import types
from tools import list_files, read_file

load_dotenv()
client = genai.Client()
MODEL = "gemini-3.8-flash"
MAX_STEPS = 10
TOOLS = {"list_files": list_files, "read_file": read_file}  # name -> real function

config = types.GenerateContentConfig(
    system_instruction=(
        "You are a code exploration agent. Use the tools to look inside the repo "
        "before answering. Only state facts you saw in files, and name the file "
        "each fact came from."
    ),
    tools=[list_files, read_file],  # the SDK turns your docstrings into tool descriptions
    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
)

import time
from google.genai import errors

def call_model(contents):
    """Call Gemini; if we hit the rate limit, wait and retry (up to 3 times)."""
    for attempt in range(3):
        try:
            return client.models.generate_content(model=MODEL, contents=contents, config=config)
        except errors.ClientError as e:
            if e.code == 429:
                print(f"Rate limit hit, waiting 60s (attempt {attempt + 1}/3)...")
                time.sleep(60)
            else:
                raise  # any other error: crash loudly so we notice it
    raise RuntimeError("Still rate limited after 3 tries")


def run_agent(repo: str, question: str) -> str:
    contents = [types.Content(role="user", parts=[types.Part(text=f"Repo: {repo}\nQuestion: {question}")])]

    for step in range(1, MAX_STEPS + 1):
        response = call_model(contents)
        if not response.candidates or response.candidates[0].content is None:
            return "Stopped: the model returned no answer (possibly blocked)."
        contents.append(response.candidates[0].content)  # remember what the model said

        if not response.function_calls:  # no tool requested = final answer
            return str(response.text)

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
                result = func(**args)
                print(f"Result: {result}"[:200])  # print first 200 chars of result
            else:
                result = f"Error: no tool named {name}. Available tools: list_files, read_file"
                print(result)

            # TODO 2: wrap the result and add it to parts:
            #         types.Part.from_function_response(
            #             name=call.name, response={"result": result}, id=call.id)
            parts.append(types.Part.from_function_response(
                name=name, response={"result": result}, id=call.id
            ))
        contents.append(types.Content(role="user", parts=parts))  # send results back

    return "Stopped: hit the step limit."


if __name__ == "__main__":
    print(run_agent("pallets/flask", "What does this repo do, and how do I run its tests?"))