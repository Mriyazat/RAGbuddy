"""Helpers for DocTree.

Talks to any OpenAI-compatible chat-completions endpoint. Configure the
endpoint via environment variables:

    LLM_BASE_URL   - base URL of the OpenAI-compatible API
                     (e.g. https://my-rorqual-node:8000/v1)
    LLM_API_KEY    - API token (any non-empty string for self-hosted vLLM)
    LLM_MODEL      - default model name to send

Falling back to OPENAI_* names is also supported for compatibility.
"""
from __future__ import annotations

import asyncio
import copy
import json
import logging
import os
import time
from datetime import datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace as config

import openai
import PyPDF2
import pymupdf
import tiktoken
import yaml
from dotenv import load_dotenv

load_dotenv()


# ── LLM client configuration ────────────────────────────────────────────────

LLM_BASE_URL = os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL")
LLM_API_KEY = (
    os.getenv("LLM_API_KEY")
    or os.getenv("OPENAI_API_KEY")
    or os.getenv("CHATGPT_API_KEY")
    or "EMPTY"
)
DEFAULT_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")


def _client_kwargs() -> dict:
    kwargs = {"api_key": LLM_API_KEY}
    if LLM_BASE_URL:
        kwargs["base_url"] = LLM_BASE_URL
    return kwargs


# ── Token counting ──────────────────────────────────────────────────────────

def _encoder(model: str | None):
    """Return a tiktoken encoder, falling back to a generic one for non-OpenAI models."""
    try:
        return tiktoken.encoding_for_model(model or DEFAULT_MODEL)
    except KeyError:
        return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str, model: str | None = None) -> int:
    if not text:
        return 0
    return len(_encoder(model).encode(text))


# ── LLM wrappers ────────────────────────────────────────────────────────────

def _chat_call(model: str, messages: list, return_finish_reason: bool = False):
    max_retries = 10
    client = openai.OpenAI(**_client_kwargs())
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=model or DEFAULT_MODEL,
                messages=messages,
                temperature=0,
            )
            content = response.choices[0].message.content
            if return_finish_reason:
                reason = (
                    "max_output_reached"
                    if response.choices[0].finish_reason == "length"
                    else "finished"
                )
                return content, reason
            return content
        except Exception as exc:
            logging.error("LLM call failed (attempt %d/%d): %s",
                          attempt + 1, max_retries, exc)
            if attempt < max_retries - 1:
                time.sleep(1)
            else:
                return ("Error", "finished") if return_finish_reason else "Error"


def ChatGPT_API(model, prompt, api_key=None, chat_history=None):
    messages = list(chat_history) if chat_history else []
    messages.append({"role": "user", "content": prompt})
    return _chat_call(model, messages)


def ChatGPT_API_with_finish_reason(model, prompt, api_key=None, chat_history=None):
    messages = list(chat_history) if chat_history else []
    messages.append({"role": "user", "content": prompt})
    return _chat_call(model, messages, return_finish_reason=True)


async def ChatGPT_API_async(model, prompt, api_key=None):
    max_retries = 10
    messages = [{"role": "user", "content": prompt}]
    for attempt in range(max_retries):
        try:
            async with openai.AsyncOpenAI(**_client_kwargs()) as client:
                response = await client.chat.completions.create(
                    model=model or DEFAULT_MODEL,
                    messages=messages,
                    temperature=0,
                )
                return response.choices[0].message.content
        except Exception as exc:
            logging.error("Async LLM call failed (attempt %d/%d): %s",
                          attempt + 1, max_retries, exc)
            if attempt < max_retries - 1:
                await asyncio.sleep(1)
            else:
                return "Error"


# ── JSON helpers ────────────────────────────────────────────────────────────

def get_json_content(response: str) -> str:
    start_idx = response.find("```json")
    if start_idx != -1:
        response = response[start_idx + 7:]
    end_idx = response.rfind("```")
    if end_idx != -1:
        response = response[:end_idx]
    return response.strip()


def extract_json(content: str):
    try:
        start_idx = content.find("```json")
        if start_idx != -1:
            start_idx += 7
            end_idx = content.rfind("```")
            json_content = content[start_idx:end_idx].strip()
        else:
            json_content = content.strip()

        json_content = json_content.replace("None", "null")
        json_content = " ".join(json_content.split())
        return json.loads(json_content)
    except json.JSONDecodeError:
        try:
            json_content = json_content.replace(",]", "]").replace(",}", "}")
            return json.loads(json_content)
        except Exception:
            logging.error("Failed to parse JSON after cleanup")
            return {}
    except Exception as exc:
        logging.error("Unexpected error while extracting JSON: %s", exc)
        return {}


# ── Tree-walking helpers ────────────────────────────────────────────────────

def write_node_id(data, node_id: int = 0) -> int:
    if isinstance(data, dict):
        data["node_id"] = str(node_id).zfill(4)
        node_id += 1
        for key in list(data.keys()):
            if "nodes" in key:
                node_id = write_node_id(data[key], node_id)
    elif isinstance(data, list):
        for item in data:
            node_id = write_node_id(item, node_id)
    return node_id


def structure_to_list(structure):
    if isinstance(structure, dict):
        nodes = [structure]
        if "nodes" in structure:
            nodes.extend(structure_to_list(structure["nodes"]))
        return nodes
    if isinstance(structure, list):
        nodes = []
        for item in structure:
            nodes.extend(structure_to_list(item))
        return nodes
    return []


# ── PDF helpers ─────────────────────────────────────────────────────────────

def get_pdf_name(pdf_path) -> str:
    if isinstance(pdf_path, str):
        return os.path.basename(pdf_path)
    if isinstance(pdf_path, BytesIO):
        meta = PyPDF2.PdfReader(pdf_path).metadata
        name = meta.title if meta and meta.title else "Untitled"
        return name.replace("/", "-")
    return "Untitled"


def get_page_tokens(pdf_path, model: str | None = None, pdf_parser: str = "PyPDF2"):
    enc = _encoder(model)
    page_list = []
    if pdf_parser == "PyPDF2":
        reader = PyPDF2.PdfReader(pdf_path)
        for page in reader.pages:
            text = page.extract_text() or ""
            page_list.append((text, len(enc.encode(text))))
        return page_list
    if pdf_parser == "PyMuPDF":
        if isinstance(pdf_path, BytesIO):
            doc = pymupdf.open(stream=pdf_path, filetype="pdf")
        else:
            doc = pymupdf.open(pdf_path)
        for page in doc:
            text = page.get_text()
            page_list.append((text, len(enc.encode(text))))
        return page_list
    raise ValueError(f"Unsupported PDF parser: {pdf_parser}")


def get_text_of_pdf_pages(pdf_pages, start_page: int, end_page: int) -> str:
    return "".join(pdf_pages[i][0] for i in range(start_page - 1, end_page))


# ── Logger ──────────────────────────────────────────────────────────────────

class JsonLogger:
    """Append-style JSON logger that mirrors entries to ./logs/<doc>_<ts>.json."""

    def __init__(self, file_path):
        pdf_name = get_pdf_name(file_path)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.filename = f"{pdf_name}_{ts}.json"
        os.makedirs("./logs", exist_ok=True)
        self.log_data: list = []

    def _filepath(self) -> str:
        return os.path.join("logs", self.filename)

    def log(self, level: str, message, **_kwargs):
        if isinstance(message, dict):
            self.log_data.append(message)
        else:
            self.log_data.append({"message": message})
        with open(self._filepath(), "w") as f:
            json.dump(self.log_data, f, indent=2)

    def info(self, message, **kwargs):
        self.log("INFO", message, **kwargs)

    def error(self, message, **kwargs):
        self.log("ERROR", message, **kwargs)

    def debug(self, message, **kwargs):
        self.log("DEBUG", message, **kwargs)

    def exception(self, message, **kwargs):
        kwargs["exception"] = True
        self.log("ERROR", message, **kwargs)


# ── Tree assembly ───────────────────────────────────────────────────────────

def list_to_tree(data):
    def parent_of(struct):
        if not struct:
            return None
        parts = str(struct).split(".")
        return ".".join(parts[:-1]) if len(parts) > 1 else None

    nodes, root_nodes = {}, []
    for item in data:
        node = {
            "title": item.get("title"),
            "start_index": item.get("start_index"),
            "end_index": item.get("end_index"),
            "nodes": [],
        }
        nodes[item.get("structure")] = node
        parent = parent_of(item.get("structure"))
        if parent and parent in nodes:
            nodes[parent]["nodes"].append(node)
        else:
            root_nodes.append(node)

    def clean(node):
        if not node["nodes"]:
            del node["nodes"]
        else:
            for child in node["nodes"]:
                clean(child)
        return node

    return [clean(n) for n in root_nodes]


def add_preface_if_needed(data):
    if not isinstance(data, list) or not data:
        return data
    first = data[0]
    if first.get("physical_index") is not None and first["physical_index"] > 1:
        data.insert(0, {"structure": "0", "title": "Preface", "physical_index": 1})
    return data


def post_processing(structure, end_physical_index):
    for i, item in enumerate(structure):
        item["start_index"] = item.get("physical_index")
        if i < len(structure) - 1:
            nxt = structure[i + 1]
            item["end_index"] = (
                nxt["physical_index"] - 1
                if nxt.get("appear_start") == "yes"
                else nxt["physical_index"]
            )
        else:
            item["end_index"] = end_physical_index

    tree = list_to_tree(structure)
    if tree:
        return tree

    for node in structure:
        node.pop("appear_start", None)
        node.pop("physical_index", None)
    return structure


def remove_structure_text(data):
    if isinstance(data, dict):
        data.pop("text", None)
        if "nodes" in data:
            remove_structure_text(data["nodes"])
    elif isinstance(data, list):
        for item in data:
            remove_structure_text(item)
    return data


def convert_physical_index_to_int(data):
    def to_int(val):
        if isinstance(val, str):
            if val.startswith("<physical_index_"):
                return int(val.split("_")[-1].rstrip(">").strip())
            if val.startswith("physical_index_"):
                return int(val.split("_")[-1].strip())
        return val if isinstance(val, int) else None

    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and "physical_index" in item:
                item["physical_index"] = to_int(item["physical_index"])
        return data
    return to_int(data)


def convert_page_to_int(data):
    for item in data:
        if "page" in item and isinstance(item["page"], str):
            try:
                item["page"] = int(item["page"])
            except ValueError:
                pass
    return data


def add_node_text(node, pdf_pages):
    if isinstance(node, dict):
        start = node.get("start_index")
        end = node.get("end_index")
        node["text"] = get_text_of_pdf_pages(pdf_pages, start, end)
        if "nodes" in node:
            add_node_text(node["nodes"], pdf_pages)
    elif isinstance(node, list):
        for item in node:
            add_node_text(item, pdf_pages)


async def generate_node_summary(node, model=None):
    prompt = (
        "You are given a part of a document. Generate a concise description "
        "of the main points covered in the partial document.\n\n"
        f"Partial Document Text:\n{node['text']}\n\n"
        "Return only the description."
    )
    return await ChatGPT_API_async(model, prompt)


async def generate_summaries_for_structure(structure, model=None):
    nodes = structure_to_list(structure)
    summaries = await asyncio.gather(
        *[generate_node_summary(n, model=model) for n in nodes]
    )
    for node, summary in zip(nodes, summaries):
        node["summary"] = summary
    return structure


def create_clean_structure_for_description(structure):
    if isinstance(structure, dict):
        clean = {k: structure[k] for k in
                 ("title", "node_id", "summary", "prefix_summary")
                 if k in structure}
        if "nodes" in structure and structure["nodes"]:
            clean["nodes"] = create_clean_structure_for_description(structure["nodes"])
        return clean
    if isinstance(structure, list):
        return [create_clean_structure_for_description(item) for item in structure]
    return structure


def generate_doc_description(structure, model=None):
    prompt = (
        "You are given the structure of a document. Generate a one-sentence "
        "description that distinguishes it from other documents.\n\n"
        f"Document Structure:\n{structure}\n\nReturn only the description."
    )
    return ChatGPT_API(model, prompt)


# ── Config loader ───────────────────────────────────────────────────────────

class ConfigLoader:
    def __init__(self, default_path: str | None = None):
        if default_path is None:
            default_path = Path(__file__).parent / "config.yaml"
        with open(default_path, "r", encoding="utf-8") as f:
            self._defaults = yaml.safe_load(f) or {}

    def load(self, user_opt=None) -> config:
        if user_opt is None:
            user = {}
        elif isinstance(user_opt, config):
            user = vars(user_opt)
        elif isinstance(user_opt, dict):
            user = user_opt
        else:
            raise TypeError("user_opt must be dict, SimpleNamespace, or None")

        unknown = set(user) - set(self._defaults)
        if unknown:
            raise ValueError(f"Unknown config keys: {unknown}")
        return config(**{**self._defaults, **user})
