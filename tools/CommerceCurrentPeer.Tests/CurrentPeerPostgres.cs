using Docker.DotNet.Models;
using Legacy.Maliev.AccountingService.Data;
using Legacy.Maliev.QuotationService.Data;
using Microsoft.EntityFrameworkCore;
using Npgsql;
using System.Security.Cryptography;
using Testcontainers.PostgreSql;

namespace Commerce.CurrentPeer.Tests;

/// <summary>Ephemeral isolated GitHub-hosted Linux database fixture; no real data or remote Docker.</summary>
public sealed class CurrentPeerPostgres : IAsyncLifetime
{
    private PostgreSqlContainer? container;
    private string Connection(string name)
        => new NpgsqlConnectionStringBuilder(container!.GetConnectionString()) { Database = name, Pooling = false, Timeout = 5, CommandTimeout = 30 }.ConnectionString;
    public InvoiceDbContext Invoice() => new(new DbContextOptionsBuilder<InvoiceDbContext>().UseNpgsql(Connection("accounting_current")).Options);
    public QuotationDbContext Quotation() => new(new DbContextOptionsBuilder<QuotationDbContext>().UseNpgsql(Connection("quotation_current")).Options);
    public QuotationRequestDbContext Request() => new(new DbContextOptionsBuilder<QuotationRequestDbContext>().UseNpgsql(Connection("request_current")).Options);

    public async Task InitializeAsync()
    {
        if (Environment.GetEnvironmentVariable("RUNNER_ENVIRONMENT") != "github-hosted" || !OperatingSystem.IsLinux()
            || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("DOCKER_HOST")) || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("DOCKER_CONTEXT")))
            throw new InvalidOperationException("Current-peer test requires an isolated GitHub-hosted local Docker runner.");
        var name = "accounting-current-peer-" + Guid.NewGuid().ToString("N");
        container = new PostgreSqlBuilder("postgres:18-alpine").WithDockerEndpoint("unix:///var/run/docker.sock")
            .WithName(name).WithLabel("maliev.proof.owner", "accounting-current-peer")
            .WithDatabase("owned_current").WithPassword(Convert.ToHexString(RandomNumberGenerator.GetBytes(32)))
            .WithCreateParameterModifier(p =>
            {
                p.HostConfig ??= new HostConfig();
                p.HostConfig.PortBindings ??= new Dictionary<string, IList<PortBinding>>();
                p.HostConfig.PortBindings["5432/tcp"] = [new PortBinding { HostIP = "127.0.0.1", HostPort = "" }];
                p.HostConfig.Tmpfs = new Dictionary<string, string> { ["/var/lib/postgresql"] = "rw,noexec,nosuid,size=536870912" };
            }).Build();
        try
        {
            await container.StartAsync();
            await using var connection = new NpgsqlConnection(Connection("owned_current"));
            await connection.OpenAsync();
            foreach (var database in new[] { "accounting_current", "quotation_current", "request_current" })
            {
                await using var create = new NpgsqlCommand($"CREATE DATABASE {database}", connection);
                await create.ExecuteNonQueryAsync();
            }
            await using var invoice = Invoice(); await invoice.Database.MigrateAsync();
            await using var quotation = Quotation(); await quotation.Database.MigrateAsync();
            await using var requests = Request(); await requests.Database.MigrateAsync();
        }
        catch { await DisposeAsync(); throw; }
    }

    public async Task DisposeAsync()
    {
        if (container is not null) await container.DisposeAsync();
    }
}
