package backend

import (
	"syscall"
	"testing"
)

func TestIsLocalResourceErrorWindowsRawCodes(t *testing.T) {
	for _, code := range []syscall.Errno{4, 10024, 10048, 10049, 10055} {
		if !IsLocalResourceError(localDialTestError(code)) {
			t.Fatalf("Windows local dial resource code not recognized: %d", code)
		}
	}
	for _, code := range []syscall.Errno{6, 8, 1450, 10035, 10060, 10061, 11001} {
		if IsLocalResourceError(localDialTestError(code)) {
			t.Fatalf("unapproved Windows error misclassified: %d", code)
		}
	}
}
