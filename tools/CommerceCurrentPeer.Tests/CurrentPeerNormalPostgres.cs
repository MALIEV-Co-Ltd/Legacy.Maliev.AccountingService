using Docker.DotNet.Models;
using Legacy.Maliev.AccountingService.Data;
using Legacy.Maliev.AuthService.Infrastructure;
using Legacy.Maliev.QuotationService.Data;
using Microsoft.EntityFrameworkCore;
using Npgsql;
using System.Security.Cryptography;
using Testcontainers.PostgreSql;
using DotNet.Testcontainers.Builders;
using DotNet.Testcontainers.Containers;

namespace Commerce.CurrentPeer.Tests;

/// <summary>Owns only ephemeral loopback PostgreSQL and Redis on the hosted qualification runner.</summary>
public sealed class CurrentPeerNormalPostgres : IAsyncLifetime
{
    private PostgreSqlContainer? postgres;
    private IContainer? redis;
    private readonly string redisPassword = Convert.ToHexString(RandomNumberGenerator.GetBytes(24));
    public string RedisConnection => $"127.0.0.1:{redis!.GetMappedPublicPort(6379)},password={redisPassword}";
    public string Connection(string db) => new NpgsqlConnectionStringBuilder(postgres!.GetConnectionString())
    {
        Database = db,
        Pooling = false,
        Timeout = 5,
        CommandTimeout = 30
    }.ConnectionString;
    public InvoiceDbContext Invoice() => new(new DbContextOptionsBuilder<InvoiceDbContext>().UseNpgsql(Connection("invoice")).Options);
    public PaymentDbContext Payment() => new(new DbContextOptionsBuilder<PaymentDbContext>().UseNpgsql(Connection("payment")).Options);
    public ReceiptDbContext Receipt() => new(new DbContextOptionsBuilder<ReceiptDbContext>().UseNpgsql(Connection("receipt")).Options);
    public QuotationDbContext Quotation() => new(new DbContextOptionsBuilder<QuotationDbContext>().UseNpgsql(Connection("quotation")).Options);
    public QuotationRequestDbContext Request() => new(new DbContextOptionsBuilder<QuotationRequestDbContext>().UseNpgsql(Connection("quotation_request")).Options);
    public CustomerIdentityDbContext Customer() => new(new DbContextOptionsBuilder<CustomerIdentityDbContext>().UseNpgsql(Connection("customer_identity")).Options);
    public EmployeeIdentityDbContext Employee() => new(new DbContextOptionsBuilder<EmployeeIdentityDbContext>().UseNpgsql(Connection("employee_identity")).Options);
    public RefreshSessionDbContext Refresh() => new(new DbContextOptionsBuilder<RefreshSessionDbContext>().UseNpgsql(Connection("refresh_sessions")).Options);

    public async Task InitializeAsync()
    {
        if (Environment.GetEnvironmentVariable("RUNNER_ENVIRONMENT") != "github-hosted" || !OperatingSystem.IsLinux()
            || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("DOCKER_HOST")) || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("DOCKER_CONTEXT")))
            throw new InvalidOperationException("Requires hosted local Docker without ambient overrides.");
        var run = Guid.NewGuid().ToString("N");
        postgres = new PostgreSqlBuilder("postgres:18-alpine").WithDockerEndpoint("unix:///var/run/docker.sock")
            .WithName("current-normal-pg-" + run).WithLabel("maliev.proof.owner", "current-normal")
            .WithDatabase("owned_normal").WithPassword(Convert.ToHexString(RandomNumberGenerator.GetBytes(32)))
            .WithCreateParameterModifier(p => Owned(p, "5432/tcp", "/var/lib/postgresql", 805306368)).Build();
        redis = new ContainerBuilder("redis:7.4-alpine").WithDockerEndpoint("unix:///var/run/docker.sock")
            .WithName("current-normal-redis-" + run).WithLabel("maliev.proof.owner", "current-normal")
            .WithCommand("redis-server", "--requirepass", redisPassword, "--save", "", "--appendonly", "no")
            .WithPortBinding(6379, true).WithWaitStrategy(Wait.ForUnixContainer().UntilInternalTcpPortIsAvailable(6379))
            .WithCreateParameterModifier(p => Owned(p, "6379/tcp", "/data", 16777216)).Build();
        try
        {
            await Task.WhenAll(postgres.StartAsync(), redis.StartAsync());
            await using var connection = new NpgsqlConnection(Connection("owned_normal"));
            await connection.OpenAsync();
            foreach (var database in new[] { "invoice", "receipt", "payment", "quotation", "quotation_request", "customer_identity", "employee_identity", "refresh_sessions" })
            {
                await using var create = new NpgsqlCommand($"CREATE DATABASE {database}", connection);
                await create.ExecuteNonQueryAsync();
            }
            await using var invoice = Invoice();
            await invoice.Database.MigrateAsync();
            await using var payment = Payment();
            await payment.Database.MigrateAsync();
            await using var receipt = Receipt();
            await receipt.Database.MigrateAsync();
            await using var quotation = Quotation();
            await quotation.Database.MigrateAsync();
            await using var requests = Request();
            await requests.Database.MigrateAsync();
            await using var customers = Customer();
            await customers.Database.MigrateAsync();
            await using var employees = Employee();
            await employees.Database.MigrateAsync();
            await using var sessions = Refresh();
            await sessions.Database.MigrateAsync();
        }
        catch { await DisposeAsync(); throw; }
    }

    private static void Owned(CreateContainerParameters p, string port, string path, int bytes)
    {
        p.HostConfig ??= new HostConfig();
        p.HostConfig.PortBindings ??= new Dictionary<string, IList<PortBinding>>();
        p.HostConfig.PortBindings[port] = [new PortBinding { HostIP = "127.0.0.1", HostPort = "" }];
        p.HostConfig.Tmpfs = new Dictionary<string, string> { [path] = $"rw,noexec,nosuid,size={bytes}" };
    }

    public async Task DisposeAsync()
    {
        try { if (redis is not null) await redis.DisposeAsync(); }
        finally { if (postgres is not null) await postgres.DisposeAsync(); }
    }
}
