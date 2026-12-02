package cmd

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"

	"rpy/internal/env"
	"rpy/internal/python"

	"github.com/spf13/cobra"
)

func init() {
	var requestedPython string
	command := &cobra.Command{
		Use:   "build",
		Short: "Build a wheel for the Python project in the current directory",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, args []string) error {
			return buildWheel(cmd, requestedPython)
		},
	}
	command.Flags().Bool("wheel", true, "Build a wheel (the default)")
	command.Flags().StringVar(&requestedPython, "python", "", "Python version, executable name, or path")
	command.PreRunE = func(cmd *cobra.Command, args []string) error {
		wheel, err := cmd.Flags().GetBool("wheel")
		if err == nil && !wheel {
			return fmt.Errorf("wheel is the only supported build format")
		}
		return err
	}
	rootCmd.AddCommand(command)
}

func buildInterpreter(requested string) (string, error) {
	if requested == "" {
		info, err := env.CurrentEnvInfo()
		if err != nil {
			return "", err
		}
		if info.Exists {
			if err := exec.Command(info.Python, "--version").Run(); err != nil {
				return "", fmt.Errorf("cannot run selected Python %s: %w", info.Python, err)
			}
			return info.Python, nil
		}
		interpreter, err := python.ResolveDefault()
		return interpreter.Path, err
	}
	interpreter, err := python.Resolve(requested)
	return interpreter.Path, err
}

func buildWheel(cmd *cobra.Command, requestedPython string) error {
	interpreter, err := buildInterpreter(requestedPython)
	if err != nil {
		return err
	}
	probe := exec.CommandContext(cmd.Context(), interpreter, "-I", "-c",
		"import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('build') else 42)")
	probe.Stderr = cmd.ErrOrStderr()
	if err := probe.Run(); err != nil {
		if exit, ok := err.(*exec.ExitError); ok && exit.ExitCode() == 42 {
			return fmt.Errorf("Python's build frontend is missing; install it with %s -m pip install build", buildQuote(interpreter))
		}
		return fmt.Errorf("check build frontend: %w", err)
	}
	if err := os.MkdirAll("dist", 0o755); err != nil {
		return err
	}
	// Stage this invocation's output separately from any previous builds.
	stage, err := os.MkdirTemp("dist", ".rpy-build-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(stage)
	process := exec.CommandContext(cmd.Context(), interpreter, "-I", "-m", "build", "--wheel", "--outdir", stage, ".")
	process.Stdin, process.Stdout, process.Stderr = cmd.InOrStdin(), cmd.OutOrStdout(), cmd.ErrOrStderr()
	if err := process.Run(); err != nil {
		return fmt.Errorf("build wheel: %w", err)
	}
	wheels, err := filepath.Glob(filepath.Join(stage, "*.whl"))
	if err != nil {
		return err
	}
	if len(wheels) != 1 {
		return fmt.Errorf("expected one wheel from build, found %d", len(wheels))
	}
	destination := filepath.Join("dist", filepath.Base(wheels[0]))
	if err := os.Rename(wheels[0], destination); err != nil {
		return err
	}
	fmt.Fprintf(cmd.OutOrStdout(), "\nWheel: %s\nInstall as a tool: rpy tool install %s\n", destination, buildQuote("./"+destination))
	return nil
}

func buildQuote(value string) string {
	return "'" + strings.ReplaceAll(value, "'", "'\\''") + "'"
}
