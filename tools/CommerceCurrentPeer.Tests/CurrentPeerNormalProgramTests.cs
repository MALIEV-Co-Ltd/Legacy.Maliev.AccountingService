extern alias accounting_api;
extern alias auth_api;
extern alias quotation_api;
using System.Collections.Concurrent;
using System.IdentityModel.Tokens.Jwt;
using System.Net;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Legacy.Maliev.AccountingService.Application.Interfaces;
using Legacy.Maliev.AccountingService.Application.Models;
using Legacy.Maliev.AccountingService.Data;
using Legacy.Maliev.AccountingService.Domain.Invoice;
using Legacy.Maliev.AuthService.Infrastructure;
using Legacy.Maliev.QuotationService.Domain;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Http;
using Microsoft.Extensions.Logging;
using Microsoft.IdentityModel.Tokens;
using AccountProgram = accounting_api::Program;
using AuthProgram = auth_api::Program;
using QuoteProgram = quotation_api::Program;

namespace Commerce.CurrentPeer.Tests;

/// <summary>Three actual peer Program hosts, real routing, middleware, auth issuance and workload exchange.
/// External IAM and OrderService are bounded synthetic HTTP transports; no deployment authority is used.</summary>
public sealed class CurrentPeerNormalProgramTests(CurrentPeerNormalPostgres database)
    : IClassFixture<CurrentPeerNormalPostgres>
{
    [Fact]
    public async Task NormalPrograms_EmployeeLoginAttachmentExchangeAndOwningQuotationReplay()
    {
        await using var scenario = await NormalScenario.CreateAsync(database);
        var ownership = await scenario.SeedAsync();
        var intranet = await scenario.ServiceLoginAsync("legacy-intranet");
        using (var wrong = await scenario.ExchangeAsync(ownership, intranet, ownership.InvoiceId + 1))
            Assert.True(wrong.StatusCode == HttpStatusCode.Forbidden, $"Expected wrong invoice 403, got {(int)wrong.StatusCode}; {scenario.SafeTrace()}");
        Assert.Empty(scenario.OrderCalls);
        using var issued = await scenario.ExchangeAsync(ownership, intranet, ownership.InvoiceId);
        Assert.True(issued.StatusCode == HttpStatusCode.OK, $"Expected bound capability 200, got {(int)issued.StatusCode}; {scenario.SafeTrace()}");
        var raw = (await issued.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("accessToken").GetString();
        Assert.False(string.IsNullOrWhiteSpace(raw));
        using var scope = scenario.Account.Services.CreateScope();
        var client = scope.ServiceProvider.GetRequiredService<IInvoiceEmployeeQuotationCompletionClient>();
        var result = await client.CompleteAsync(ownership, raw!, CancellationToken.None);
        Assert.Equal("Completed", result.State);
        Assert.Equal(ownership.FinancialBinding, result.FinancialBinding);
        Assert.Equal(2, result.CompletedOrders);
        Assert.Equal(2, result.TotalOrders);
        Assert.Equal(new[] { 101, 102 }, scenario.OrderCalls.Select(x => x.Id));
        Assert.Equal(1, scenario.QuotationPuts);
        var again = await client.CompleteAsync(ownership, raw!, CancellationToken.None);
        Assert.Equal(result, again);
        Assert.Equal(1, scenario.QuotationPuts);
        Assert.Equal(2, scenario.OrderCalls.Count);
        Assert.Contains("legacy-auth", scenario.RealServiceLogins);
        Assert.Contains("legacy-accounting", scenario.RealServiceLogins);
        Assert.Contains("legacy-quotation", scenario.RealServiceLogins);
        Assert.Contains(scenario.IamCalls, x => x.Principal == "employee:42" && x.Permission == "legacy.quotations.update" && x.Live);
        Assert.Contains(scenario.IamCalls, x => x.Principal == "service:legacy-auth" && x.Permission == "legacy.accounting.invoice-financial-ownership.read" && x.Live);
        Assert.Contains(scenario.IamCalls, x => x.Principal == "service:legacy-quotation" && x.Permission == "legacy.accounting.invoice-financial-ownership.read" && x.Live);
        await using var quote = database.Quotation();
        Assert.Equal(1, await quote.InvoiceCompletionOperations.CountAsync(x => x.OperationId == ownership.OperationId));
        Assert.Equal(1, await quote.AcceptedOutcomes.CountAsync(x => x.QuotationId == ownership.QuotationId));
        Assert.Empty(await quote.GoogleAnalyticsOutbox.Where(x => x.QuotationId == ownership.QuotationId).ToArrayAsync());
        Assert.Equal(0, scenario.Unmatched);
    }

    [Fact]
    public async Task NormalPrograms_LiveEmployeeDenialAndUnauthorizedReadbackFailClosed()
    {
        await using var scenario = await NormalScenario.CreateAsync(database);
        var ownership = await scenario.SeedAsync();
        var intranet = await scenario.ServiceLoginAsync("legacy-intranet");
        using var caller = scenario.Account.CreateClient();
        caller.DefaultRequestHeaders.Authorization = new("Bearer", intranet);
        using var deniedRead = await caller.GetAsync($"/internal/invoice-creation/operations/{ownership.OperationId:D}/financial-ownership");
        Assert.Contains(deniedRead.StatusCode, new[] { HttpStatusCode.Unauthorized, HttpStatusCode.Forbidden });
        var deniedBody = await deniedRead.Content.ReadAsStringAsync();
        Assert.DoesNotContain(ownership.FinancialBinding, deniedBody, StringComparison.Ordinal);
        scenario.EmployeeAllowed = false;
        using var denied = await scenario.ExchangeAsync(ownership, intranet, ownership.InvoiceId);
        Assert.True(denied.StatusCode == HttpStatusCode.Forbidden, $"Expected live denial 403, got {(int)denied.StatusCode}; {scenario.SafeTrace()}");
        Assert.Empty(scenario.OrderCalls);
        Assert.Equal(0, scenario.QuotationPuts);
        Assert.Contains(scenario.IamCalls, x => x.Principal == "employee:42" && x.Permission == "legacy.quotations.update" && x.Live);
        await using var quote = database.Quotation();
        Assert.False(await quote.InvoiceCompletionOperations.AnyAsync(x => x.OperationId == ownership.OperationId));
        Assert.False(await quote.AcceptedOutcomes.AnyAsync(x => x.QuotationId == ownership.QuotationId));
        Assert.Equal(0, scenario.Unmatched);
    }

    private sealed class NormalScenario : IAsyncDisposable
    {
        private const string AuthOrigin = "https://current-normal-auth.invalid";
        private const string AccountOrigin = "https://current-normal-accounting.invalid";
        private const string QuoteOrigin = "https://current-normal-quotation.invalid";
        private const string IamOrigin = "https://current-normal-iam.invalid";
        private const string OrderOrigin = "https://current-normal-order.invalid";
        private const string Audience = "current-normal-services";
        private const string IamAudience = "current-normal-iam";
        private readonly RSA rsa = RSA.Create(2048);
        private readonly Dictionary<string, string> credentials = new(StringComparer.Ordinal);
        private readonly string employeePassword = Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
        private readonly string liveCredential = Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
        private readonly CurrentPeerNormalPostgres database;
        public WebApplicationFactory<AuthProgram> Auth { get; }
        public WebApplicationFactory<AccountProgram> Account { get; }
        public WebApplicationFactory<QuoteProgram> Quote { get; }
        public ConcurrentQueue<(int Id, string Key)> OrderCalls { get; } = new();
        public ConcurrentQueue<(string Principal, string Permission, bool Live)> IamCalls { get; } = new();
        public ConcurrentQueue<string> RealServiceLogins { get; } = new();
        public ConcurrentQueue<string> BoundaryTrace { get; } = new();
        public string SafeTrace() => string.Join(" | ", BoundaryTrace) + " IAM:" +
            string.Join(" | ", IamCalls.Select(x => $"{x.Principal}:{x.Permission}:{x.Live}")) +
            " successful fixture logins:" + string.Join(",", RealServiceLogins) + $" unmatched:{Unmatched}";

        public bool EmployeeAllowed { get; set; } = true;
        public int QuotationPuts;
        public int Unmatched;
        private string employeeToken = null!;

        private NormalScenario(CurrentPeerNormalPostgres database)
        {
            this.database = database;
            foreach (var name in new[] { "legacy-auth", "legacy-accounting", "legacy-quotation", "legacy-intranet" })
                credentials.Add(name, Convert.ToHexString(RandomNumberGenerator.GetBytes(32)));
            Auth = new Factory<AuthProgram>(this, "AuthService", "legacy-auth");
            Account = new Factory<AccountProgram>(this, "AccountingService", "legacy-accounting");
            Quote = new Factory<QuoteProgram>(this, "QuotationService", "legacy-quotation");
        }

        public static async Task<NormalScenario> CreateAsync(CurrentPeerNormalPostgres database)
        {
            var s = new NormalScenario(database);
            try
            {
                await using (var employee = database.Employee())
                {
                    var row = new LegacyIdentityRow
                    {
                        Id = "employee:42",
                        DatabaseID = 42,
                        UserName = "current-normal@example.invalid",
                        NormalizedUserName = "CURRENT-NORMAL@EXAMPLE.INVALID",
                        Email = "current-normal@example.invalid",
                        NormalizedEmail = "CURRENT-NORMAL@EXAMPLE.INVALID",
                        EmailConfirmed = true,
                        SecurityStamp = Guid.NewGuid().ToString("D"),
                        ConcurrencyStamp = Guid.NewGuid().ToString("D"),
                        LockoutEnabled = true
                    };
                    // Fixture is shared across cases; rotate a fresh synthetic identity and delete only owned previous fixture state.
                    var old = await employee.Users.SingleOrDefaultAsync(x => x.Id == row.Id);
                    if (old is not null)
                    {
                        old.SecurityStamp = row.SecurityStamp;
                        old.ConcurrencyStamp = row.ConcurrencyStamp;
                        old.PasswordHash = new PasswordHasher<LegacyIdentityRow>().HashPassword(old, s.employeePassword);
                    }
                    else
                    {
                        row.PasswordHash = new PasswordHasher<LegacyIdentityRow>().HashPassword(row, s.employeePassword);
                        employee.Users.Add(row);
                    }
                    await employee.SaveChangesAsync();
                }
                // Start all three hosts before any boundary transport may dispatch to them.
                using var auth = s.Auth.CreateClient();
                using var account = s.Account.CreateClient();
                using var quotation = s.Quote.CreateClient();
                using var login = await auth.PostAsJsonAsync("/auth/v1/login",
                    new { userName = "current-normal@example.invalid", password = s.employeePassword, identityKind = 1 });
                Assert.Equal(HttpStatusCode.OK, login.StatusCode);
                s.employeeToken = (await login.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("accessToken").GetString()!;
                return s;
            }
            catch { await s.DisposeAsync(); throw; }
        }

        public async Task<InvoiceFinancialOwnership> SeedAsync()
        {
            await using var quoteDb = database.Quotation();
            var date = new DateTime(2026, 10, 6, 1, 2, 3, DateTimeKind.Unspecified);
            var row = new Quotation
            {
                CustomerId = 42,
                EmployeeId = 42,
                CurrencyId = 764,
                Period = 30,
                ExpirationDate = new DateTime(2035, 1, 1),
                Subtotal = 12,
                Total = 12,
                CreatedDate = date,
                ModifiedDate = date
            };
            quoteDb.Quotations.Add(row);
            await quoteDb.SaveChangesAsync();
            quoteDb.OrderLinks.AddRange(new QuotationOrderLink { QuotationId = row.Id, OrderId = 101 },
                new QuotationOrderLink { QuotationId = row.Id, OrderId = 102 });
            await quoteDb.SaveChangesAsync();
            await using var invoiceDb = database.Invoice();
            var op = Guid.NewGuid();
            var origin = new InvoiceNotificationOrigin(AuthOrigin, "employee:42", "service:legacy-intranet");
            await new InvoiceCreationAdmissionStore(invoiceDb).AdmitAsync(op, row.Id, origin, new string('D', 64), CancellationToken.None);
            await new InvoiceCreationStore(invoiceDb, TimeProvider.System).CreateAsync(
                new Invoice { Number = "SYN-NORMAL-" + op.ToString("N"), CustomerId = 42, Total = 12m },
                [new InvoiceOrderItem { Description = "synthetic owned", Quantity = 3, UnitPrice = 4m }],
                new(op, row.Id, origin, date), CancellationToken.None);
            return await new InvoiceFinancialOwnershipStore(invoiceDb).ReadAsync(op, CancellationToken.None);
        }

        public async Task<string> ServiceLoginAsync(string name)
        {
            using var client = Auth.CreateClient();
            using var response = await client.PostAsJsonAsync("/auth/v1/service/login", new { clientId = name, clientSecret = credentials[name] });
            Assert.Equal(HttpStatusCode.OK, response.StatusCode);
            return (await response.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("accessToken").GetString()!;
        }

        public async Task<HttpResponseMessage> ExchangeAsync(InvoiceFinancialOwnership row, string intranet, int invoiceId)
        {
            using var client = Auth.CreateClient();
            using var request = new HttpRequestMessage(HttpMethod.Post, "/auth/v1/exchange/quotation-invoice-completion");
            request.Headers.Authorization = new("Bearer", intranet);
            request.Content = JsonContent.Create(new
            {
                employeeAccessToken = employeeToken,
                quotationId = row.QuotationId,
                operationId = row.OperationId.ToString("D"),
                invoiceId
            });
            return await client.SendAsync(request);
        }

        private Dictionary<string, string?> Settings(string service)
        {
            var result = new Dictionary<string, string?>
            {
                ["Jwt:Issuer"] = AuthOrigin,
                ["Jwt:Audience"] = Audience,
                ["Jwt:IamAudience"] = IamAudience,
                ["Jwt:PublicKey"] = Convert.ToBase64String(Encoding.UTF8.GetBytes(rsa.ExportSubjectPublicKeyInfoPem())),
                ["Services:Auth:BaseUrl"] = AuthOrigin,
                ["Services:IAMService:BaseUrl"] = IamOrigin,
                ["Services:IAM:BaseUrl"] = IamOrigin,
                ["IAM:LivePermissionChecks:Credential"] = liveCredential,
                ["ServiceAuthentication:ClientId"] = service,
                ["ServiceAuthentication:ClientSecret"] = credentials[service],
                ["Features:ResourceScopedAuthEnabled"] = "true",
                ["ConnectionStrings:redis"] = database.RedisConnection,
                ["Cache:RedisEnabled"] = "true",
                ["Cache:AllowInMemoryFallback"] = "false",
                ["CORS:AllowedOrigins:0"] = "https://current-normal-proof.invalid",
                ["OTEL_EXPORTER_OTLP_ENDPOINT"] = "",
                ["Observability:RuntimeMetricsEnabled"] = "false"
            };
            if (service == "legacy-auth")
            {
                result["Jwt:PrivateKeyPem"] = rsa.ExportPkcs8PrivateKeyPem();
                result["Jwt:KeyId"] = "owned-current-normal-proof";
                result["ConnectionStrings:CustomerIdentity"] = database.Connection("customer_identity");
                result["ConnectionStrings:EmployeeIdentity"] = database.Connection("employee_identity");
                result["ConnectionStrings:RefreshSessions"] = database.Connection("refresh_sessions");
                result["Services:AccountingService:BaseUrl"] = AccountOrigin;
                result["EmployeeRecovery:Enabled"] = "false";
                result["QualificationIntrospection:Enabled"] = "false";
                var grants = new Dictionary<string, string[]>
                {
                    ["legacy-auth"] = ["iam.auth.check-permission", "legacy.accounting.invoice-financial-ownership.read"],
                    ["legacy-accounting"] = ["iam.auth.check-permission", "legacy.quotations.update"],
                    ["legacy-quotation"] = ["iam.auth.check-permission", "legacy.accounting.invoice-financial-ownership.read", "legacy.orders.update", "legacy.order-status.write"],
                    ["legacy-intranet"] = ["legacy-auth.quotation-invoice-completion.issue"]
                };
                var profiles = new Dictionary<string, string>
                {
                    ["legacy-auth"] = "AuthService",
                    ["legacy-accounting"] = "AccountingService",
                    ["legacy-quotation"] = "QuotationService"
                };
                foreach (var (client, values) in grants)
                {
                    result[$"ServiceClients:Clients:{client}:SecretSha256"] = ServiceClientCredential.HashSecret(credentials[client]);
                    for (var i = 0; i < values.Length; i++)
                        result[$"ServiceClients:Clients:{client}:Permissions:{i}"] = values[i];
                    if (profiles.TryGetValue(client, out var profile))
                        result[$"ServiceClients:Clients:{client}:IamServiceName"] = profile;
                }
            }
            if (service == "legacy-accounting")
            {
                result["ConnectionStrings:InvoiceDbContext"] = database.Connection("invoice");
                result["ConnectionStrings:PaymentDbContext"] = database.Connection("payment");
                result["ConnectionStrings:ReceiptDbContext"] = database.Connection("receipt");
                result["Services:Quotation"] = QuoteOrigin;
            }
            if (service == "legacy-quotation")
            {
                result["ConnectionStrings:QuotationDbContext"] = database.Connection("quotation");
                result["ConnectionStrings:QuotationRequestDbContext"] = database.Connection("quotation_request");
                result["Services:Accounting:BaseUrl"] = AccountOrigin;
                result["Services:Order:BaseUrl"] = OrderOrigin;
                result["QuotationInvoiceCompletion:Enabled"] = "true";
                result["QualificationAuthority:Enabled"] = "false";
                result["GoogleAnalyticsMeasurementProtocol:Enabled"] = "false";
            }
            return result;
        }

        private sealed class Factory<T>(NormalScenario scenario, string name, string service) : WebApplicationFactory<T> where T : class
        {
            protected override void ConfigureWebHost(IWebHostBuilder builder)
            {
                builder.UseEnvironment(service == "legacy-auth" ? "Testing" : "Production");
                builder.UseContentRoot(Path.GetFullPath(Path.Combine(AppContext.BaseDirectory,
                    $"../../../../../.joined-current/Legacy.Maliev.{name}/Legacy.Maliev.{name}.Api")));
                foreach (var (key, value) in scenario.Settings(service)) builder.UseSetting(key, value);
                builder.ConfigureLogging(logging => logging.ClearProviders());
                // Replace only outbound transport. Real handlers, authorization, JWT middleware and business DI remain.
                builder.ConfigureTestServices(services => services.PostConfigureAll<HttpClientFactoryOptions>(options =>
                    options.HttpMessageHandlerBuilderActions.Add(http => http.PrimaryHandler = new Boundary(scenario))));
            }
        }

        private sealed class Boundary(NormalScenario owner) : HttpMessageHandler
        {
            protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
            {
                var uri = request.RequestUri ?? throw new InvalidOperationException("Boundary URI missing.");
                // All paths and hostnames here are synthetic. No query, payload, bearer, credentials,
                // headers or exception message are recorded.
                var label = $"{request.Method} {uri.Host}{uri.AbsolutePath}";
                owner.BoundaryTrace.Enqueue(label + " request");
                try
                {
                    var response = await DispatchAsync(request, cancellationToken);
                    owner.BoundaryTrace.Enqueue(label + $" => {(int)response.StatusCode}");
                    return response;
                }
                catch (Exception exception)
                {
                    owner.BoundaryTrace.Enqueue(label + " exception:" + exception.GetType().Name);
                    throw;
                }
            }

            private async Task<HttpResponseMessage> DispatchAsync(HttpRequestMessage request, CancellationToken cancellationToken)
            {
                var uri = request.RequestUri ?? throw new InvalidOperationException("Boundary URI missing.");
                if (uri.Host == new Uri(AuthOrigin).Host && request.Method == HttpMethod.Post &&
                    uri.AbsolutePath is "/auth/v1/service/login" or "/auth/v1/service/iam-login")
                {
                    // No credentials are logged; only fixture service ID is retained.
                    using var body = JsonDocument.Parse(await request.Content!.ReadAsStringAsync(cancellationToken));
                    var client = body.RootElement.GetProperty("clientId").GetString()!;
                    using var auth = new HttpMessageInvoker(owner.Auth.Server.CreateHandler());
                    var response = await auth.SendAsync(request, cancellationToken);
                    if (response.IsSuccessStatusCode) owner.RealServiceLogins.Enqueue(client);
                    return response;
                }
                if (uri.Host == new Uri(AccountOrigin).Host && request.Method == HttpMethod.Get &&
                    uri.AbsolutePath.StartsWith("/internal/invoice-creation/operations/", StringComparison.Ordinal)
                    && uri.AbsolutePath.EndsWith("/financial-ownership", StringComparison.Ordinal))
                {
                    // Record only boolean predicates from the synthetic test JWT; never the JWT or claim values.
                    var token = new JwtSecurityTokenHandler().ReadJwtToken(request.Headers.Authorization!.Parameter!);
                    var subjects = token.Claims.Where(c => c.Type == "sub").Select(c => c.Value).ToArray();
                    var kinds = token.Claims.Where(c => c.Type == "identity_kind").Select(c => c.Value).ToArray();
                    var permissions = token.Claims.Where(c => c.Type == "permissions").Select(c => c.Value).ToArray();
                    owner.BoundaryTrace.Enqueue("ownership-token predicates:" +
                        $" expected-subject={subjects is ["service:legacy-auth"] or ["service:legacy-quotation"]}" +
                        $" service-kind={kinds is ["service"]}" +
                        $" exact-read-permission={permissions.Contains("legacy.accounting.invoice-financial-ownership.read")}" +
                        $" wildcard={permissions.Any(p => p.Contains('*'))}" +
                        $" forbidden-claim={token.Claims.Any(c => c.Type is "executor" or "sid" or "role" or System.Security.Claims.ClaimTypes.Role)}");
                    using var account = new HttpMessageInvoker(owner.Account.Server.CreateHandler());
                    return await account.SendAsync(request, cancellationToken);
                }
                if (uri.Host == new Uri(QuoteOrigin).Host && uri.AbsolutePath.StartsWith("/quotations/", StringComparison.Ordinal))
                {
                    if (request.Method == HttpMethod.Put && uri.AbsolutePath.EndsWith("/decision", StringComparison.Ordinal))
                        Interlocked.Increment(ref owner.QuotationPuts);
                    else if (request.Method != HttpMethod.Get || !uri.AbsolutePath.Contains("/invoice-completion/operations/", StringComparison.Ordinal))
                        throw new InvalidOperationException("Unexpected Quotation route refused.");
                    using var quote = new HttpMessageInvoker(owner.Quote.Server.CreateHandler());
                    return await quote.SendAsync(request, cancellationToken);
                }
                if (uri.Host == new Uri(IamOrigin).Host && request.Method == HttpMethod.Post &&
                    uri.AbsolutePath == "/iam/v1/auth/check-permission")
                {
                    owner.ValidateWorkload(request);
                    using var body = JsonDocument.Parse(await request.Content!.ReadAsStringAsync(cancellationToken));
                    var root = body.RootElement;
                    var principal = Text(root, "principalId");
                    var permission = Text(root, "permissionId");
                    var live = Element(root, "bypassCache").GetBoolean();
                    // Detach the string/null from the disposable request JsonDocument before
                    // JsonContent serializes the synthetic response on the receiving side.
                    var resource = Element(root, "resourcePath").GetString();
                    if (live)
                    {
                        Assert.Equal(owner.liveCredential, request.Headers.GetValues("X-Maliev-IAM-Live-Check-Key").Single());
                    }
                    owner.IamCalls.Enqueue((principal, permission, live));
                    var allowed = (principal, permission) switch
                    {
                        ("employee:42", "legacy.quotations.update") => owner.EmployeeAllowed,
                        ("service:legacy-intranet", "legacy-auth.quotation-invoice-completion.issue") => true,
                        ("service:legacy-auth", "legacy.accounting.invoice-financial-ownership.read") => true,
                        ("service:legacy-quotation", "legacy.accounting.invoice-financial-ownership.read") => true,
                        ("service:legacy-accounting", "legacy.quotations.update") => true,
                        _ => false
                    };
                    owner.BoundaryTrace.Enqueue($"synthetic-IAM allowed={allowed}");
                    return new HttpResponseMessage(HttpStatusCode.OK)
                    {
                        Content = JsonContent.Create(new
                        {
                            principalId = principal,
                            permissionId = permission,
                            resourcePath = resource,
                            allowed,
                            fromCache = false,
                            latencyMs = 0
                        })
                    };
                }
                if (uri.Host == new Uri(OrderOrigin).Host && request.Method == HttpMethod.Post)
                {
                    owner.ValidateWorkload(request);
                    var pieces = uri.AbsolutePath.Split('/', StringSplitOptions.RemoveEmptyEntries);
                    Assert.Equal(4, pieces.Length);
                    Assert.Equal("orderstatuses", pieces[0]);
                    Assert.Equal("histories", pieces[1]);
                    Assert.Equal("accepted", pieces[3]);
                    owner.OrderCalls.Enqueue((int.Parse(pieces[2]), request.Headers.GetValues("Idempotency-Key").Single()));
                    return new(HttpStatusCode.Created);
                }
                Interlocked.Increment(ref owner.Unmatched);
                throw new InvalidOperationException("Unexpected outbound host or path refused before network.");
            }

            private static JsonElement Element(JsonElement value, string name) =>
                value.EnumerateObject().Single(x => string.Equals(x.Name, name, StringComparison.OrdinalIgnoreCase)).Value;
            private static string Text(JsonElement value, string name) => Element(value, name).GetString()!;
        }

        private void ValidateWorkload(HttpRequestMessage request)
        {
            var header = request.Headers.Authorization;
            Assert.Equal("Bearer", header?.Scheme);
            var handler = new JwtSecurityTokenHandler { MapInboundClaims = false };
            var principal = handler.ValidateToken(header!.Parameter!, new TokenValidationParameters
            {
                IssuerSigningKey = new RsaSecurityKey(rsa) { CryptoProviderFactory = new CryptoProviderFactory { CacheSignatureProviders = false } },
                ValidateIssuerSigningKey = true,
                ValidIssuer = AuthOrigin,
                ValidateIssuer = true,
                ValidAudiences = [Audience, IamAudience],
                ValidateAudience = true,
                ValidateLifetime = true,
                ClockSkew = TimeSpan.FromSeconds(5),
                ValidAlgorithms = [SecurityAlgorithms.RsaSha256]
            }, out _);
            Assert.Equal("service", principal.FindFirst("identity_kind")?.Value);
            Assert.Contains(principal.FindFirst("sub")?.Value, new[]
            {
                "service:legacy-auth", "service:legacy-accounting", "service:legacy-quotation",
                "system:service:auth", "system:service:accounting", "system:service:quotation"
            });
        }

        public async ValueTask DisposeAsync()
        {
            await Quote.DisposeAsync();
            await Account.DisposeAsync();
            await Auth.DisposeAsync();
            rsa.Dispose();
        }
    }
}
