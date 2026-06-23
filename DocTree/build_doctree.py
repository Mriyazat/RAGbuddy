"""Command-line entry point for DocTree.

Usage:
    python build_doctree.py --pdf_path "path/to/file.pdf" \
        --model meta-llama/Meta-Llama-3.1-8B-Instruct
"""
import argparse
import json
import os

from doctree import build_doctree_main, ConfigLoader


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build a hierarchical DocTree index from a PDF document."
    )
    parser.add_argument("--pdf_path", required=True, type=str,
                        help="Path to the PDF file to index.")
    parser.add_argument("--model", type=str, default=None,
                        help="LLM model name (default: value in config.yaml).")
    parser.add_argument("--output_dir", type=str, default="./results",
                        help="Directory to write the resulting JSON tree to.")

    parser.add_argument("--toc-check-pages", type=int, default=None)
    parser.add_argument("--max-pages-per-node", type=int, default=None)
    parser.add_argument("--max-tokens-per-node", type=int, default=None)
    parser.add_argument("--if-add-node-id", type=str, default=None)
    parser.add_argument("--if-add-node-summary", type=str, default=None)
    parser.add_argument("--if-add-doc-description", type=str, default=None)
    parser.add_argument("--if-add-node-text", type=str, default=None)

    args = parser.parse_args()

    if not args.pdf_path.lower().endswith(".pdf"):
        raise ValueError("Input file must have a .pdf extension")
    if not os.path.isfile(args.pdf_path):
        raise FileNotFoundError(f"PDF file not found: {args.pdf_path}")

    user_opt = {k: v for k, v in {
        "model": args.model,
        "toc_check_page_num": args.toc_check_pages,
        "max_page_num_each_node": args.max_pages_per_node,
        "max_token_num_each_node": args.max_tokens_per_node,
        "if_add_node_id": args.if_add_node_id,
        "if_add_node_summary": args.if_add_node_summary,
        "if_add_doc_description": args.if_add_doc_description,
        "if_add_node_text": args.if_add_node_text,
    }.items() if v is not None}

    opt = ConfigLoader().load(user_opt)
    tree = build_doctree_main(args.pdf_path, opt)

    pdf_name = os.path.splitext(os.path.basename(args.pdf_path))[0]
    os.makedirs(args.output_dir, exist_ok=True)
    output_file = os.path.join(args.output_dir, f"{pdf_name}_tree.json")

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(tree, f, indent=2, ensure_ascii=False)

    print(f"DocTree written to: {output_file}")


if __name__ == "__main__":
    main()
