// Package jupyter runs the shared-environment Jupyter lifecycle helper.
package jupyter

import (
	_ "embed"
	"fmt"
	"os"
	"os/exec"
	"strconv"

	"rpy/internal/env"
)

//go:embed lifecycle.py
var lifecycle string

func Run(action, name, dir string, port int, noBrowser bool, sshHost string, localPort int) error {
	if name == "." || name == ".." {
		return fmt.Errorf("invalid shared environment name %q", name)
	}
	info, err := env.SharedEnvInfo(name)
	if err != nil {
		return err
	}
	args := []string{"-I", "-c", "SOURCE = " + strconv.Quote(lifecycle) + "\n" + lifecycle, action, name, dir, strconv.Itoa(port), sshHost, strconv.Itoa(localPort)}
	if noBrowser {
		args = append(args, "--no-browser")
	}
	cmd := exec.Command(info.Python, args...)
	cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
	return cmd.Run()
}
