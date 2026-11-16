package cmd

import (
	"rpy/internal/jupyter"

	"github.com/spf13/cobra"
)

func init() {
	group := &cobra.Command{Use: "jupyter", Short: "Manage background JupyterLab servers for shared environments"}
	for _, action := range []string{"start", "status", "stop"} {
		var dir string
		var port int
		var noBrowser bool
		var sshHost string
		var localPort int
		command := &cobra.Command{
			Use: action + " <name>", Short: action + " a managed JupyterLab server",
			Args: cobra.ExactArgs(1),
			RunE: func(cmd *cobra.Command, args []string) error {
				return jupyter.Run(action, args[0], dir, port, noBrowser, sshHost, localPort)
			},
		}
		if action != "stop" {
			command.Flags().StringVar(&sshHost, "ssh-host", "", "SSH destination for copyable tunnel command (default user@hostname)")
			command.Flags().IntVar(&localPort, "local-port", 8888, "Local tunnel port on the other computer")
		}
		if action == "start" {
			command.Flags().StringVar(&dir, "dir", "", "Notebook root (default home directory)")
			command.Flags().IntVar(&port, "port", 0, "Local port (default let Jupyter choose)")
			command.Flags().BoolVar(&noBrowser, "no-browser", false, "Print the authenticated URL without opening a browser")
		}
		group.AddCommand(command)
	}
	envCmd.AddCommand(group)
}
