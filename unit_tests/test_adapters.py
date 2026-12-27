import pytest
from autodococr.adapters import decode_output

@pytest.mark.parametrize("text", ['{"fields":{"vin_pin":123}}', '{"fields":{"secret":"x"}}', '{broken'])
def test_malformed_structured_output_rejected(text):
    with pytest.raises(ValueError):
        decode_output(text)

def test_markdown_json_fences():
    result = decode_output('```json\n{"document_type":"sts","fields":{"vin_pin":"ABC1234"}}\n```')
    assert result.fields["vin_pin"] == "ABC1234"
