package jupyter

import (
	"os/exec"
	"testing"
)

func TestLifecycle(t *testing.T) {
	cmd := exec.Command("python3", "-m", "unittest", "discover", "-s", ".")
	if output, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("lifecycle tests: %v\n%s", err, output)
	}
}
