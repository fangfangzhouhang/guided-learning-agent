"""Probe real local retrieval and the evidence gate without an API call."""
import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["LLM_API_KEY"] = ""
os.environ.setdefault("OMP_NUM_THREADS", "4")


def main():
    from app import grounding, llm, rag

    if not rag.available():
        raise SystemExit("Missing index. Run python -m tools.build_rag --check first.")
    if llm.enabled() or llm.visitor_teacher or llm.private_teacher:
        raise SystemExit("Offline probe only")
    queries = [
        ("为什么 Re 能稳定静态工作点？", ("静态工作点", "偏置")),
        ("怎么判断 NPN 三极管的工作区？", ("三极管结构",)),
        ("为什么共射放大电路会反相？", ("共射放大",)),
        ("如何做红烧肉？", ()),
    ]
    misses = []
    for query, expected in queries:
        out = grounding.answer("probe", query, "", [], query)
        sources = [s["source"] for s in out["sources"]]
        ok = (any(word in source for source in sources for word in expected)
              if expected else not sources and out.get("reason") == "no_evidence")
        print("OK" if ok else "MISS", query, sources or out.get("reason"), flush=True)
        if not ok:
            misses.append(query)
    print(f"Post-filter retrieval: {len(queries) - len(misses)}/{len(queries)}")
    return int(bool(misses))


if __name__ == "__main__":
    raise SystemExit(main())
