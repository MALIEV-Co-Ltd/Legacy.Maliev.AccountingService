using System.Text.RegularExpressions;

namespace Legacy.Maliev.AccountingService.Tests;

public sealed class PublishWorkflowPermissionContractTests
{
    [Fact]
    public void PublishWorkflow_ScopesOidcToPublishJobs()
    {
        var source = File.ReadAllText(Path.Combine(
            FindRoot(),
            ".github",
            "workflows",
            "publish-image.yml"));

        var jobsIndex = source.IndexOf("\njobs:", StringComparison.Ordinal);
        Assert.True(jobsIndex > 0, "The publish workflow must define a jobs section.");
        var workflowHeader = source[..jobsIndex];
        Assert.Contains("permissions:", workflowHeader, StringComparison.Ordinal);
        Assert.Contains("  contents: read", workflowHeader, StringComparison.Ordinal);
        Assert.DoesNotContain("id-token: write", workflowHeader, StringComparison.OrdinalIgnoreCase);

        var publishJobs = Regex.Matches(
            source,
            @"(?ms)^  publish(?:-[^:\r\n]+)?:\r?\n(?<body>.*?)(?=^  [A-Za-z0-9_-]+:\s*\r?$|\z)");
        Assert.NotEmpty(publishJobs);
        foreach (Match publishJob in publishJobs)
        {
            var job = publishJob.Groups["body"].Value;
            Assert.Contains("permissions:", job, StringComparison.Ordinal);
            Assert.Contains("contents: read", job, StringComparison.Ordinal);
            Assert.Contains("id-token: write", job, StringComparison.Ordinal);
            Assert.Contains("actions: read", job, StringComparison.Ordinal);
            Assert.Contains("if: vars.LEGACY_DEPLOY_ENABLED == 'true'", job, StringComparison.Ordinal);
            Assert.Contains("uses: MALIEV-Co-Ltd/Legacy.Maliev.Workflows/.github/workflows/publish-image.yml@503e8846390a597c267d2889b33a9c26863389b3", job, StringComparison.Ordinal);
            Assert.Contains("legacy-service-defaults-ref: f938b4b6cb9976ea94fb190f753f77dc84948b56", job, StringComparison.Ordinal);
            Assert.Contains("compatibility-contracts-ref: fe17b8cea8ace3eef5434f8b29c9038f5c975613", job, StringComparison.Ordinal);
            Assert.Contains("dockerfile: Legacy.Maliev.AccountingService.Api/Dockerfile", job, StringComparison.Ordinal);
            Assert.Contains("context: .", job, StringComparison.Ordinal);
        }

        var deploymentGate = Regex.Match(
            source,
            @"(?ms)^  deployment-gate:\r?\n(?<body>.*?)(?=^  [A-Za-z0-9_-]+:\s*\r?$|\z)");
        Assert.True(deploymentGate.Success, "The disabled deployment path must remain explicit.");
        if (deploymentGate.Success)
        {
            Assert.DoesNotContain("id-token: write", deploymentGate.Groups["body"].Value, StringComparison.OrdinalIgnoreCase);
            Assert.Contains("if: vars.LEGACY_DEPLOY_ENABLED != 'true'", deploymentGate.Groups["body"].Value, StringComparison.Ordinal);
        }
    }

    private static string FindRoot()
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory is not null)
        {
            var workflow = Path.Combine(directory.FullName, ".github", "workflows", "publish-image.yml");
            if (File.Exists(workflow))
            {
                return directory.FullName;
            }

            directory = directory.Parent;
        }

        throw new DirectoryNotFoundException("The publish workflow root was not found.");
    }
}
