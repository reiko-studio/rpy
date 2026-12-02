package cmd

import (
	"fmt"
	"runtime/debug"
	"strings"
)

var releaseVersion string // Set by install.py from the nearest version tag.
var builtAt string        // UTC timestamp supplied by install.py.

func versionReport() string {
	version := releaseVersion
	if version == "" {
		version = "dev"
	}
	revision := "unknown"
	if info, ok := debug.ReadBuildInfo(); ok {
		var dirty bool
		for _, setting := range info.Settings {
			switch setting.Key {
			case "vcs.revision":
				revision = setting.Value
			case "vcs.modified":
				dirty = setting.Value == "true"
			}
		}
		if len(revision) > 12 {
			revision = revision[:12]
		}
		if dirty {
			revision += "-dirty"
		}
	}
	timestamp := builtAt
	if timestamp == "" {
		timestamp = "unknown"
	}
	if strings.HasSuffix(version, "+") {
		return fmt.Sprintf("%s (unreleased, commit %s, built %s)", version, revision, timestamp)
	}
	return fmt.Sprintf("%s (commit %s, built %s)", version, revision, timestamp)
}
