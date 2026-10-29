package api

import "bytes"

// sseJSONVisibleContent reads validated, canonical field names without
// reflection or copying content. Ambiguous keys fall back to encoding/json.
func sseJSONVisibleContent(data []byte) (bool, bool) {
	choices, handled := sseJSONField(data, []byte("choices"))
	if !handled {
		return false, false
	}
	if len(choices) == 0 || choices[0] == 'n' {
		return false, true
	}
	if choices[0] != '[' {
		return false, true
	}
	visible := false
	for i := skipWS(choices, 1); choices[i] != ']'; {
		end, _ := skipValue(choices, i)
		delta, ok := sseJSONField(choices[i:end], []byte("delta"))
		if !ok {
			return false, false
		}
		if len(delta) != 0 && delta[0] != 'n' {
			if delta[0] != '{' {
				return false, true
			}
			content, ok := sseJSONField(delta, []byte("content"))
			if !ok {
				return false, false
			}
			if len(content) > 2 && (content[0] == '"' ||
				(content[0] == '[' && len(bytes.TrimSpace(content[1:len(content)-1])) > 0)) {
				visible = true
			}
		}
		i = skipWS(choices, end)
		if choices[i] == ',' {
			i = skipWS(choices, i+1)
		}
	}
	return visible, true
}

// The input must already pass json.Valid. Duplicate, escaped and differently
// cased matching names use the original decoder's field merging semantics.
func sseJSONField(object, want []byte) ([]byte, bool) {
	i := skipWS(object, 0)
	if i >= len(object) || object[i] != '{' {
		// A null struct is accepted by encoding/json; all other types require
		// its schema checks, including non-object elements of choices.
		return nil, i < len(object) && object[i] == 'n'
	}
	var value []byte
	for i = skipWS(object, i+1); object[i] != '}'; {
		keyEnd, _ := skipJSONString(object, i)
		key := object[i+1 : keyEnd-1]
		if bytes.IndexByte(key, '\\') >= 0 {
			return nil, false
		}
		start := skipWS(object, skipWS(object, keyEnd)+1)
		end, _ := skipValue(object, start)
		if bytes.EqualFold(key, want) {
			if value != nil || !bytes.Equal(key, want) {
				return nil, false
			}
			value = object[start:end]
		}
		i = skipWS(object, end)
		if object[i] == ',' {
			i = skipWS(object, i+1)
		}
	}
	return value, true
}
