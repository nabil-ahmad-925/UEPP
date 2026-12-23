from types import SimpleNamespace

from uepp.config.settings import AppConfig
from uepp.ingestion.context import StageContext
from uepp.ingestion.runner import stage_breakdown
from uepp.schemas.ingestion import Char, Line, Page
from uepp.services.concept_service import is_fragment, is_reference
from uepp.services.pdf_service import _repeated_margins
from uepp.services.skip_service import describe, pages_to_skip

CONFIG = AppConfig().ingestion


def page(number, lines, margin=()):
    body = [Line([Char(c) for c in text], (0, 100 + 20 * i, 100, 110 + 20 * i), 0, 10) for i, text in enumerate(lines)]
    return Page(pdf_page=number, width=600, height=800, lines=body, margin_lines=list(margin))


def test_a_header_that_changes_with_each_chapter_is_still_a_header():
    # 12 pages; chapter 1 header on pages 1-6, chapter 2 header on pages 7-12; the body line differs every page.
    texts = [[("Chapter 1 - Plans" if n < 6 else "Chapter 2 - Maps", 60.0), (f"Body text number {n}", 300.0)]
             for n in range(12)]
    found = _repeated_margins(texts, 800.0, CONFIG["layout"])
    assert all(found[n] == {0} for n in range(12))


def test_a_heading_repeated_far_apart_is_not_a_header():
    texts = [[("General", 90.0)] if n in (0, 40, 80) else [(f"Heading {chr(97 + n % 26)}{chr(97 + n // 26)}", 90.0)] for n in range(90)]
    found = _repeated_margins(texts, 800.0, CONFIG["layout"])
    assert not any(found)


def test_cover_contents_and_blank_pages_make_no_nodes():
    pages = [
        page(1, ["Plans Preparation Manual", "Cover title"]),
        page(2, ["Table of Contents", "Chapter 1 ........ 1-1"]),
        page(3, ["Section 1-1 ........ 1-1"] * 8),
        page(4, ["1-1.1 Purpose", "This manual sets standards."]),
        page(5, ["THIS PAGE INTENTIONALLY LEFT BLANK"]),
        page(6, ["1-1.2 Scope", "It applies to all projects."]),
    ]
    skipped = pages_to_skip(pages, CONFIG["skip_pages"])
    assert skipped == {1: "cover", 2: "contents", 3: "contents", 5: "blank"}
    assert describe(skipped) == "cover 1; contents 2-3; blank 5"


def test_a_cover_is_kept_when_there_is_no_contents_page():
    pages = [page(1, ["Short report"]), page(2, ["1 Purpose", "Text of the report."])]
    assert pages_to_skip(pages, CONFIG["skip_pages"]) == {}


def test_references_with_a_title_and_scraps_are_not_concepts():
    assert is_reference("Section 2-1.3 “Scales”") and is_reference("Table 9.1A (see above)")
    assert not is_reference("Section 4 lines") and not is_reference("cross section")
    assert all(map(is_fragment, ("24", "1'", "A", "-")))
    assert not any(map(is_fragment, ("A10D", "I-5", "ft", "10 ft", "Scales")))


def test_stage_timer_breaks_a_stage_into_ai_work_and_database_time():
    db = SimpleNamespace(seconds=7.5, sessions=9)
    ctx = StageContext(SimpleNamespace(db=db), {}, None, "2")
    ctx.add_time("ai:classify_pair", 12.0, 78)
    ctx.add_time("save nodes", 3.25)
    ctx.add_usage("classify_pair", [SimpleNamespace(usage={"gpt-x": {"input_tokens": 1200, "output_tokens": 80}},
                                                    traced=False)])
    lines = stage_breakdown(ctx, 30.0, (2.0, 4))
    assert "tokens in 1,200 out 80" in lines[1]
    assert "database: 5.5 s in 5 sessions" in lines[0] and "AI questions: 12.0 s" in lines[0]
    assert lines[1].split()[:2] == ["ai", "classify_pair"] and "78 calls" in lines[1]
    assert lines[2].startswith("    work save nodes") and "3.2 s" in lines[2] or "3.3 s" in lines[2]


def test_contents_that_runs_past_the_front_pages_is_skipped_to_its_end():
    front = CONFIG["skip_pages"]["front_pages"]
    pages = [page(1, ["Highway Design Manual"])]
    pages += [page(n, [f"Topic {n} ........ {n}-1"] * 8, margin=["Table of Contents"]) for n in range(2, front + 20)]
    pages += [page(front + 20, ["11.1 Organization", "The Division of Design is part of Project Delivery."])]
    pages += [page(n, ["More design text."]) for n in range(front + 21, front + 60)]
    skipped = pages_to_skip(pages, CONFIG["skip_pages"])
    assert describe(skipped) == f"cover 1; contents 2-{front + 19}"


def test_a_back_index_is_skipped_but_a_front_page_called_index_is_not():
    pages = [page(1, ["Index", "This front page lists the parts of the report."])]
    pages += [page(n, [f"{n}.1 Text", "Design text that states rules."]) for n in range(2, 60)]
    pages += [page(n, ["AASHTO STANDARDS", "82.3", "ABANDONMENT", "62.3"], margin=["Highway Design Manual", "Index"])
              for n in range(60, 64)]
    assert describe(pages_to_skip(pages, CONFIG["skip_pages"])) == "index 60-63"


def test_server_logs_are_also_written_to_the_log_file(tmp_path):
    import logging
    from uepp.config.settings import Settings
    from uepp.core.logging import add_log_file, configure_logging

    path = tmp_path / "logs" / "uepp.log"
    configure_logging(path)
    add_log_file(path)                                  # a second call adds no second copy
    logging.getLogger("uepp.test").warning("stage 2 failed on page 7")
    logging.getLogger("uvicorn.error").error("Exception in ASGI application")
    for name in ("", "uvicorn"):
        logger = logging.getLogger(name)
        mine = [h for h in logger.handlers if getattr(h, "baseFilename", None) == str(path.resolve())]
        assert len(mine) == 1
        mine[0].flush()
        logger.removeHandler(mine[0])
        mine[0].close()
    text = path.read_text()
    assert "stage 2 failed on page 7" in text and "Exception in ASGI application" in text
    assert Settings(_env_file=None, log_file="").log_file is None


def test_a_stages_log_lines_go_on_its_langsmith_trace_including_those_from_worker_threads():
    import logging
    from unittest import mock
    from langchain_core.runnables.config import ContextThreadPoolExecutor
    from langsmith import Client, trace, tracing_context
    from uepp.core.logging import TIMER, collect_stage_logs, configure_logging
    from uepp.core.tracing import attach_log

    configure_logging()
    client = mock.MagicMock(spec=Client)
    logging.getLogger("uepp.test").warning("before the stage")
    with tracing_context(enabled=True, client=client):
        with trace("ingestion:2", "chain", parent="ignore") as run, collect_stage_logs() as lines:
            logging.getLogger("uepp.test").warning("page 7 has no text")
            with ContextThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(lambda i: logging.getLogger("uepp.chains").warning("retry %s", i), [1, 2]))
            logging.getLogger("langsmith.client").warning("403 Forbidden")
            logging.getLogger(TIMER).info("$$$ segment stage total time: 1.00 s $$$")
            attach_log(run, lines)
    log = run.metadata["log"]
    assert "page 7 has no text" in log and "retry 1" in log and "retry 2" in log and "stage total time" in log
    assert "before the stage" not in log and "403 Forbidden" not in log
    assert run.metadata["log_lines"] == 4


def test_a_very_long_stage_log_keeps_its_last_lines():
    from langsmith.run_trees import RunTree
    from uepp.core import tracing

    run = RunTree(name="ingestion:5", run_type="chain")
    tracing.attach_log(run, [f"line {i}" for i in range(30_000)])
    assert len(run.metadata["log"]) < tracing.LOG_LIMIT + 100
    assert run.metadata["log"].endswith("line 29999") and run.metadata["log_lines"] == 30_000
    tracing.attach_log(run, [])                        # nothing logged: nothing added, no error
    tracing.attach_log(None, ["x"])


def test_every_ai_call_counts_its_tokens_retries_included():
    from langchain_core.messages import AIMessage
    from langchain_core.runnables import RunnableLambda
    from pydantic import BaseModel
    from uepp.ingestion.chains.base import AIStep, ask_model

    class Out(BaseModel):
        ok: bool

    answers = iter([{"parsed": None, "parsing_error": "bad"}, {"parsed": Out(ok=True)}])

    def answer(_messages):
        raw = AIMessage(content="", response_metadata={"model_name": "gpt-x"},
                        usage_metadata={"input_tokens": 700, "output_tokens": 50, "total_tokens": 750,
                                        "input_token_details": {"cache_read": 512}})
        return {**next(answers), "raw": raw}

    result = ask_model(AIStep("check_rule_wording", Out, "system", lambda p, o: None), RunnableLambda(answer), {})
    assert result.output.ok
    assert result.usage == {"gpt-x": {"input_tokens": 1400, "output_tokens": 100, "total_tokens": 1500,
                                      "input_token_details": {"cache_read": 1024}}}


def test_the_stage_trace_gets_the_tokens_of_the_calls_it_did_not_see():
    from unittest import mock
    from langsmith import Client, trace, tracing_context
    from uepp.core.tracing import attach_usage

    usage = {("check_rule_wording", "gpt-x"): {
        "calls": 30, "untraced_calls": 5,
        "tokens": {"input_tokens": 3000, "output_tokens": 300, "total_tokens": 3300},
        "untraced_tokens": {"input_tokens": 500, "output_tokens": 50, "total_tokens": 550}}}
    client = mock.MagicMock(spec=Client)
    with tracing_context(enabled=True, client=client):
        with trace("HDM · 2 segment", "chain", parent="ignore") as run:
            attach_usage(run, usage, "openai")
    created = [c.kwargs or c.args[0] for c in client.create_run.call_args_list]
    sent = str(client.mock_calls)
    assert "tokens of 5 untraced calls" in sent and "'ls_model_name': 'gpt-x'" in sent
    assert "'input_tokens': 500" in sent and "'output_tokens': 50" in sent      # only the unseen calls
    assert run.metadata["ai_usage"]["check_rule_wording | gpt-x"] == {"calls": 30, "input_tokens": 3000,
                                                                      "output_tokens": 300}
    assert created

    off = mock.MagicMock(spec=Client)
    with tracing_context(enabled=False, client=off):
        with trace("HDM · 2 segment", "chain", parent="ignore") as run:
            attach_usage(run, usage, "openai")                     # tracing off: nothing is sent
    assert not off.mock_calls


def test_the_stage_trace_is_named_after_the_manual():
    from types import SimpleNamespace
    from uepp.ingestion.runner import trace_name

    def ctx(**doc):
        return SimpleNamespace(document={"document_id": "d1", **doc}, stage="3a")

    assert trace_name(ctx(title="HDMcombined.pdf", short_name="HDM")) == "HDM_concepts"
    assert trace_name(ctx(title="HDMcombined 882025 (2).pdf", short_name=None)) == "HDMcombined 882025 (2)_concepts"


def test_a_stage_sends_at_most_25_ai_questions_to_langsmith_across_all_its_steps():
    from types import SimpleNamespace
    from uepp.ingestion.context import StageContext

    config = SimpleNamespace(ingestion={"tracing": {"ai_calls_per_stage": 25}})
    ctx = StageContext(SimpleNamespace(config=config), {}, None, "2")
    assert [ctx.take_trace_slots(n) for n in (10, 977, 4835, 1)] == [10, 15, 0, 0]


def test_polling_the_run_status_makes_no_langsmith_trace():
    from uepp.services import ingestion_service

    for polled in (ingestion_service.run_status, ingestion_service.latest_run):
        assert not hasattr(polled, "__wrapped__"), f"{polled.__name__} is traced"
