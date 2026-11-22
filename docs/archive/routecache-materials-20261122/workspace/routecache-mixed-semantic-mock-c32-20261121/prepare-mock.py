"""Build the prior fixture-aware Mock with compact request-digest fixtures."""

import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "routecache-l3-fast-design-20261116-01" / "candidate"


def replace_once(content, old, new):
    if content.count(old) != 1:
        raise ValueError("The archived Mock source did not match the fixture overlay.")
    return content.replace(old, new, 1)


def main():
    source = SOURCE / "services" / "mock-backend" / "answer_fixture.go"
    text = source.read_text(encoding="utf-8")
    text = replace_once(
        text, 'Request json.RawMessage `json:"request"`',
        'Request json.RawMessage `json:"request,omitempty"`\n\t\tRequestSHA256 string `json:"request_sha256,omitempty"`',
    )
    text = replace_once(text, 'doc.Schema != "routecache-mock-answers-v1"',
                        '(doc.Schema != "routecache-mock-answers-v1" && doc.Schema != "routecache-mock-answer-digests-v2")')
    text = replace_once(
        text,
        '''		var request chatRequest
		if json.Unmarshal(row.Request, &request) != nil || request.Model == "" || len(request.Messages) == 0 {
			return nil, fmt.Errorf("invalid request in fixture entry %d", i)
		}
		key, err := fixtureRequestKey(row.Request)
		if err != nil {
			return nil, fmt.Errorf("invalid identity in fixture entry %d", i)
		}''',
        '''		var key string
		if doc.Schema == "routecache-mock-answer-digests-v2" {
			decoded, err := hex.DecodeString(row.RequestSHA256)
			if len(row.Request) != 0 || err != nil || len(decoded) != sha256.Size {
				return nil, fmt.Errorf("invalid compact identity in fixture entry %d", i)
			}
			key = hex.EncodeToString(decoded)
		} else {
			var request chatRequest
			if json.Unmarshal(row.Request, &request) != nil || request.Model == "" || len(request.Messages) == 0 {
				return nil, fmt.Errorf("invalid request in fixture entry %d", i)
			}
			var err error
			key, err = fixtureRequestKey(row.Request)
			if err != nil {
				return nil, fmt.Errorf("invalid identity in fixture entry %d", i)
			}
		}''',
    )
    overlay_source = ROOT / "mock-answer-overlay.go"
    overlay_source.write_text(text, encoding="utf-8")
    subprocess.run(["gofmt", "-w", str(overlay_source)], check=True)
    overlay = ROOT / "mock-overlay.json"
    overlay.write_text(json.dumps({"Replace": {str(source): str(overlay_source)}}), encoding="utf-8")
    subprocess.run(["go", "build", "-buildvcs=false", "-trimpath", "-overlay", str(overlay),
                    "-o", str(ROOT / "mock-backend.exe"), "./services/mock-backend"],
                   cwd=SOURCE, check=True)


if __name__ == "__main__":
    main()
