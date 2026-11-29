"""Pipeline diagram colours follow the process stage."""

from rfp_app.ui import diagram


def _fill_of(node_id: str, stage: int) -> str:
    node = next(node for node in diagram.PIPELINE_NODES if node.node_id == node_id)
    return diagram._fill(node, stage)


def test_current_stage_is_highlighted_and_later_ones_pending():
    assert _fill_of("review1", 1) == diagram.CURRENT_FILL
    assert _fill_of("ingest", 1) == diagram.DONE_FILL
    assert _fill_of("pricereq", 1) == diagram.PENDING_FILL


def test_reaching_the_final_stage_marks_every_node_done():
    fills = {diagram._fill(node, diagram.FINAL_STAGE) for node in diagram.PIPELINE_NODES}

    assert fills == {diagram.DONE_FILL}
