extern alias accounting_api;
extern alias auth_api;
extern alias quotation_api;
using System.Globalization;
using System.Net;
using System.Net.Http.Json;
using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Legacy.Maliev.AccountingService.Application.Models;
using Legacy.Maliev.AccountingService.Data;
using Legacy.Maliev.AccountingService.Domain.Invoice;
using Legacy.Maliev.AuthService.Infrastructure;
using Legacy.Maliev.QuotationService.Application.Interfaces;
using Legacy.Maliev.QuotationService.Application.Models;
using Legacy.Maliev.QuotationService.Application.Services;
using Legacy.Maliev.QuotationService.Data;
using Legacy.Maliev.QuotationService.Domain;
using Maliev.Aspire.ServiceDefaults.IAM;
using Maliev.Aspire.ServiceDefaults.LegacyAuth;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Options;
using Microsoft.IdentityModel.Tokens;
using Moq;
using Npgsql;
using Testcontainers.PostgreSql;
using AuthOwnership = Legacy.Maliev.AuthService.Application.InvoiceFinancialOwnership;
using AuthContract = Legacy.Maliev.AuthService.Application.InvoiceFinancialOwnershipContract;
using AuthStatus = Legacy.Maliev.AuthService.Application.InvoiceFinancialOwnershipStatus;
using AccountController = accounting_api::Legacy.Maliev.AccountingService.Api.Controllers.Invoice.InvoiceFinancialOwnershipController;
using AccountVerifier = accounting_api::Legacy.Maliev.AccountingService.Api.Authorization.InvoiceCompletionCapabilityVerifier;
using AuthReader = auth_api::Legacy.Maliev.AuthService.Api.Authorization.InvoiceFinancialOwnershipClient;
using AuthLive = auth_api::Legacy.Maliev.AuthService.Api.Authorization.QuotationInvoiceLiveAuthorityClient;
using QuotationController = quotation_api::Legacy.Maliev.QuotationService.Api.Controllers.QuotationsController;
using QuoteVerifier = quotation_api::Legacy.Maliev.QuotationService.Api.Authorization.QuotationInvoiceCapabilityVerifier;
using QuoteAuthority = quotation_api::Legacy.Maliev.QuotationService.Api.Authorization.QuotationInvoiceCompletionAuthority;
using QuoteFinancial = quotation_api::Legacy.Maliev.QuotationService.Api.Authorization.QuotationInvoiceFinancialAuthorityClient;

namespace Commerce.CurrentPeer.Tests;

/// <summary>
/// Test-first provider/consumer contract bridge, through actual peer action methods and data stores.
/// The in-memory transport maps only the actual fixed route contracts; ordinary middleware/DI,
/// workload login and live IAM service are not asserted by this lane.
/// </summary>
public sealed class CurrentPeerBindingTests(CurrentPeerPostgres database) : IClassFixture<CurrentPeerPostgres>
{
    private const string Issuer = "https://current-peer-proof.invalid";
    private const string Audience = "current-peer-proof";
    private static readonly JsonSerializerOptions Pascal = new() { PropertyNamingPolicy = null };

    [Fact]
    public async Task AccountingPersistedOwnership_ActualAuthReadMint_AccountingVerifierRejectsChangedBinding()
    {
        await using var scenario = await Scenario.CreateAsync(database);
        var authority = await scenario.AuthReadAsync();
        Assert.Equal(AuthStatus.Verified, authority.Status);
        Assert.NotNull(authority.Ownership);
        Assert.True(AuthContract.IsCanonical(authority.Ownership));
        Assert.Equal(scenario.Ownership.FinancialBinding, authority.Ownership.FinancialBinding);
        Assert.Equal(scenario.Ownership.OperationId.ToString("D"), authority.Ownership.OperationId);
        var compact = scenario.IssuerInstance.IssueQuotationInvoiceAttachment(authority.Ownership.EmployeeSubject,
            authority.Ownership, scenario.Clock.GetUtcNow(), 90).Value;
        var requester = Principal("service:legacy-intranet");
        var verifier = new AccountVerifier(scenario.Config, scenario.Clock);
        Assert.True(verifier.Verify(compact, requester, scenario.Ownership));
        Assert.False(verifier.Verify(compact, requester, scenario.Ownership with { InvoiceId = scenario.Ownership.InvoiceId + 1 }));
        Assert.False(verifier.Verify(compact, requester, scenario.Ownership with { FinancialBinding = new string('F', 64) }));
        Assert.False(verifier.Verify(compact, Principal("service:legacy-accounting"), scenario.Ownership));
        Assert.Throws<ArgumentException>(() => scenario.IssuerInstance.IssueQuotationInvoiceAttachment("employee:999",
            authority.Ownership, scenario.Clock.GetUtcNow(), 90));
    }

    [Fact]
    public async Task RealQuotationRepository_PartialRetryAndCompletedReadback_AccountingClientVerifiesOneOwningOperation()
    {
        await using var scenario = await Scenario.CreateAsync(database);
        await scenario.ReadAndMintAsync();
        scenario.Orders.FailSecond = true;
        using var transport = scenario.CreateQuotationHandler();
        using var http = new HttpClient(transport, disposeHandler: false) { BaseAddress = new Uri("https://quotation-proof.invalid") };
        using var client = new InvoiceEmployeeQuotationCompletionClient(http, scenario.Clock);
        var first = await client.CompleteAsync(scenario.Ownership, scenario.Capability, CancellationToken.None);
        Assert.Equal("OrdersPartial", first.State);
        Assert.Equal(1, first.CompletedOrders);
        Assert.Equal(2, first.TotalOrders);
        Assert.Equal(scenario.Ownership.FinancialBinding, first.FinancialBinding);
        var prior = await scenario.Repository.ReadAsync(scenario.Ownership.OperationId, CancellationToken.None);
        Assert.NotNull(prior);
        Assert.Equal(new[] { 101 }, prior.CompletedOrderIds);
        scenario.Orders.FailSecond = false;
        var completed = await client.CompleteAsync(scenario.Ownership, scenario.Capability, CancellationToken.None);
        Assert.Equal("Completed", completed.State);
        Assert.Equal(2, completed.CompletedOrders);
        Assert.Equal(first.DecisionOrderVersion, completed.DecisionOrderVersion);
        Assert.Equal(first.FinancialBinding, completed.FinancialBinding);
        Assert.Equal(new[] { 101, 102, 102 }, scenario.Orders.Calls.Select(x => x.Id));
        Assert.Equal(scenario.Orders.Calls[1].Key, scenario.Orders.Calls[2].Key);
        var calls = scenario.Orders.Calls.Count;
        var puts = transport.PutCount;
        var replay = await client.CompleteAsync(scenario.Ownership, scenario.Capability, CancellationToken.None);
        Assert.Equal(completed, replay);
        Assert.Equal(puts, transport.PutCount);
        Assert.Equal(calls, scenario.Orders.Calls.Count);
        Assert.Equal(1, await scenario.Quote.InvoiceCompletionOperations.CountAsync(x => x.OperationId == scenario.Ownership.OperationId));
        Assert.Equal(1, await scenario.Quote.AcceptedOutcomes.CountAsync(x => x.QuotationId == scenario.Ownership.QuotationId));
        Assert.Empty(await scenario.Quote.GoogleAnalyticsOutbox.Where(x => x.QuotationId == scenario.Ownership.QuotationId).ToArrayAsync());
        Assert.Equal(scenario.Ownership.InvoiceId, (await scenario.Quote.Quotations.AsNoTracking().SingleAsync(x => x.Id == scenario.Ownership.QuotationId)).InvoiceId);
    }

    [Fact]
    public async Task LostDecisionAcknowledgment_ActualOwnerReadbackRecoversWithoutSecondPut()
    {
        await using var scenario = await Scenario.CreateAsync(database);
        await scenario.ReadAndMintAsync();
        using var transport = scenario.CreateQuotationHandler();
        transport.LoseFirstPutResponse = true;
        using var http = new HttpClient(transport, disposeHandler: false) { BaseAddress = new Uri("https://quotation-proof.invalid") };
        using var client = new InvoiceEmployeeQuotationCompletionClient(http, scenario.Clock);
        var used = await client.CompleteAsync(scenario.Ownership, scenario.Capability, CancellationToken.None);
        Assert.Equal("Completed", used.State);
        Assert.Equal(1, transport.PutCount);
        Assert.Equal(new[] { 101, 102 }, scenario.Orders.Calls.Select(x => x.Id));
        var replay = await client.CompleteAsync(scenario.Ownership, scenario.Capability, CancellationToken.None);
        Assert.Equal(used, replay);
        Assert.Equal(1, transport.PutCount);
        Assert.Equal(2, scenario.Orders.Calls.Count);
    }

    [Fact]
    public async Task ActualOperationStore_CompetingClaimAndIncompleteCompletionFailClosed()
    {
        await using var scenario = await Scenario.CreateAsync(database);
        var r = scenario.Ownership;
        var authority = new QuotationInvoiceCompletionContext(r.OperationId, r.QuotationId, r.InvoiceId,
            r.OriginIssuer, r.EmployeeSubject, r.RequesterSubject, "service:legacy-accounting",
            r.OriginalQuotationVersion, r.FinancialBinding, "invoice-creation-financial-v1");
        await scenario.Repository.ApplyAsync(authority, CancellationToken.None);
        var first = Guid.NewGuid();
        var second = Guid.NewGuid();
        Assert.True(await scenario.Repository.ClaimAsync(r.OperationId, first, CancellationToken.None));
        Assert.False(await scenario.Repository.ClaimAsync(r.OperationId, second, CancellationToken.None));
        Assert.False(await scenario.Repository.CheckpointAsync(r.OperationId, first, [101], "Completed", CancellationToken.None));
        await scenario.Repository.ReleaseAsync(r.OperationId, first, CancellationToken.None);
        Assert.True(await scenario.Repository.ClaimAsync(r.OperationId, second, CancellationToken.None));
        Assert.False(await scenario.Repository.CheckpointAsync(r.OperationId, first, [101], "OrdersPartial", CancellationToken.None));
        Assert.True(await scenario.Repository.CheckpointAsync(r.OperationId, second, [101], "OrdersPartial", CancellationToken.None));
        var retained = await scenario.Repository.ReadAsync(r.OperationId, CancellationToken.None);
        Assert.NotNull(retained);
        Assert.Equal("OrdersPartial", retained.Receipt.State);
        Assert.Equal(new[] { 101 }, retained.CompletedOrderIds);
        await scenario.Repository.ReleaseAsync(r.OperationId, second, CancellationToken.None);
        Assert.Empty(scenario.Orders.Calls);
    }

    [Theory]
    [InlineData("wrong-invoice")]
    [InlineData("wrong-operation")]
    [InlineData("wrong-binding")]
    [InlineData("live-denied")]
    [InlineData("live-unavailable")]
    public async Task QuotationOwningReadbackRejectsForeignAuthorityWithoutEffects(string mutation)
    {
        await using var scenario = await Scenario.CreateAsync(database);
        await scenario.ReadAndMintAsync();
        using var transport = scenario.CreateQuotationHandler();
        using var http = new HttpClient(transport, disposeHandler: false) { BaseAddress = new Uri("https://quotation-proof.invalid") };
        using var client = new InvoiceEmployeeQuotationCompletionClient(http, scenario.Clock);
        var actual = await client.CompleteAsync(scenario.Ownership, scenario.Capability, CancellationToken.None);
        var changes = scenario.Orders.Calls.Count;
        var puts = transport.PutCount;
        var mutated = mutation switch
        {
            "wrong-invoice" => scenario.Ownership with { InvoiceId = scenario.Ownership.InvoiceId + 1 },
            "wrong-operation" => scenario.Ownership with { OperationId = Guid.NewGuid() },
            "wrong-binding" => scenario.Ownership with { FinancialBinding = new string('E', 64) },
            _ => scenario.Ownership
        };
        if (mutation == "live-denied") scenario.IamAllowed = false;
        if (mutation == "live-unavailable") scenario.IamUnavailable = true;
        var proof = mutation == "wrong-binding" ? scenario.IssuerInstance.IssueQuotationInvoiceAttachment(
            mutated.EmployeeSubject, ToAuth(mutated), scenario.Clock.GetUtcNow(), 90).Value : scenario.Capability;
        var error = await Record.ExceptionAsync(() => client.CompleteAsync(mutated, proof, CancellationToken.None));
        Assert.True(error is InvoiceCreationConflictException or InvoiceCreationUnavailableException);
        Assert.Equal(puts, transport.PutCount);
        Assert.Equal(changes, scenario.Orders.Calls.Count);
        var retained = await scenario.Repository.ReadAsync(scenario.Ownership.OperationId, CancellationToken.None);
        Assert.Equal(actual.FinancialBinding, retained!.Receipt.FinancialBinding);
        Assert.Equal(actual.CompletedOrders, retained.Receipt.CompletedOrders);
    }

    private static ClaimsPrincipal Principal(string subject, params string[] permissions) =>
        new(new ClaimsIdentity(new[] { new Claim("sub", subject), new Claim("identity_kind", "service") }
            .Concat(permissions.Select(p => new Claim("permissions", p))), "synthetic-test"));

    private static AuthOwnership ToAuth(InvoiceFinancialOwnership row) =>
        JsonSerializer.Deserialize<AuthOwnership>(JsonSerializer.Serialize(row, Pascal), Pascal)!;

    private sealed class Scenario : IAsyncDisposable
    {
        private readonly RSA key = RSA.Create(2048);
        private readonly InvoiceDbContext invoice;
        public QuotationDbContext Quote { get; }
        private readonly QuotationRequestDbContext requests;
        public TimeProvider Clock { get; } = TimeProvider.System;
        public RsaAccessTokenIssuer IssuerInstance { get; }
        public IConfiguration Config { get; }
        public InvoiceFinancialOwnership Ownership { get; private set; } = null!;
        public QuotationRepository Repository { get; }
        public string Capability { get; private set; } = null!;
        public RecordingOrders Orders { get; } = new();
        public bool IamAllowed { get; set; } = true;
        public bool IamUnavailable { get; set; }
        private readonly ServiceProvider services;
        private readonly QuotationDecisionWorkflow workflow;
        private readonly QuoteAuthority quoteAuthority;
        private readonly HttpClient quoteFinancialHttp;
        private readonly JwtOptions jwt;
        private readonly RsaSecurityKey publicKey;

        private Scenario(CurrentPeerPostgres db)
        {
            invoice = db.Invoice();
            Quote = db.Quotation();
            requests = db.Request();
            jwt = new()
            {
                Issuer = CurrentPeerBindingTests.Issuer,
                Audience = Audience,
                KeyId = "current-peer-owned-proof",
                PrivateKeyPem = key.ExportPkcs8PrivateKeyPem()
            };
            publicKey = new RsaSecurityKey(key) { CryptoProviderFactory = new CryptoProviderFactory { CacheSignatureProviders = false } };
            IssuerInstance = new(Options.Create(jwt));
            Config = new ConfigurationBuilder().AddInMemoryCollection(new Dictionary<string, string?>
            {
                ["Jwt:Issuer"] = CurrentPeerBindingTests.Issuer,
                ["Jwt:PublicKey"] = Convert.ToBase64String(Encoding.UTF8.GetBytes(key.ExportSubjectPublicKeyInfoPem())),
                ["QuotationInvoiceCompletion:Enabled"] = "true",
                ["ServiceAuthentication:ClientId"] = "legacy-auth",
                ["Services:Auth:BaseUrl"] = CurrentPeerBindingTests.Issuer,
                ["Services:AccountingService:BaseUrl"] = "https://accounting-proof.invalid"
            }).Build();
            Repository = new(Quote, requests, new NullCache(), Clock);
            workflow = new(Repository, Orders, Repository);
            var live = new Mock<IIamServiceClient>(MockBehavior.Strict);
            live.Setup(x => x.CheckPermissionLiveAsync(It.IsAny<string>(), It.IsAny<string>(), It.IsAny<string?>(), It.IsAny<CancellationToken>()))
                .Returns((string who, string permission, string? resource, CancellationToken _) =>
                {
                    Assert.Equal("employee:42", who);
                    Assert.Equal("legacy.quotations.update", permission);
                    Assert.Equal($"/quotations/{Ownership.QuotationId}", resource);
                    return IamUnavailable ? Task.FromException<bool>(new HttpRequestException("synthetic unavailable")) : Task.FromResult(IamAllowed);
                });
            quoteFinancialHttp = new HttpClient(new AccountReadHandler(this, "service:legacy-quotation"))
            { BaseAddress = new Uri("https://accounting-proof.invalid") };
            services = new ServiceCollection().AddSingleton(new QuoteFinancial(quoteFinancialHttp)).BuildServiceProvider();
            quoteAuthority = new(new QuoteVerifier(Config, Clock), live.Object, Clock, Config, services);
        }

        public static async Task<Scenario> CreateAsync(CurrentPeerPostgres db)
        {
            var s = new Scenario(db);
            try
            {
                var baseDate = new DateTime(2026, 10, 6, 1, 2, 3, DateTimeKind.Unspecified);
                var quote = new Quotation
                {
                    CustomerId = 42,
                    EmployeeId = 42,
                    CurrencyId = 764,
                    Period = 30,
                    ExpirationDate = baseDate.AddDays(30),
                    Subtotal = 12,
                    Total = 12,
                    CreatedDate = baseDate,
                    ModifiedDate = baseDate
                };
                s.Quote.Quotations.Add(quote);
                await s.Quote.SaveChangesAsync();
                s.Quote.OrderLinks.AddRange(new QuotationOrderLink { QuotationId = quote.Id, OrderId = 101 },
                    new QuotationOrderLink { QuotationId = quote.Id, OrderId = 102 });
                await s.Quote.SaveChangesAsync();
                var operation = Guid.NewGuid();
                var origin = new InvoiceNotificationOrigin(CurrentPeerBindingTests.Issuer, "employee:42", "service:legacy-intranet");
                await new InvoiceCreationAdmissionStore(s.invoice).AdmitAsync(operation, quote.Id, origin, new string('C', 64), CancellationToken.None);
                await new InvoiceCreationStore(s.invoice, s.Clock).CreateAsync(
                    new Invoice { Number = "SYN-CURRENT-" + operation.ToString("N"), CustomerId = 42, Total = 12m },
                    [new InvoiceOrderItem { Description = "synthetic", Quantity = 3, UnitPrice = 4m }],
                    new(operation, quote.Id, origin, baseDate), CancellationToken.None);
                s.Ownership = await new InvoiceFinancialOwnershipStore(s.invoice).ReadAsync(operation, CancellationToken.None);
                return s;
            }
            catch { await s.DisposeAsync(); throw; }
        }

        public async Task<Legacy.Maliev.AuthService.Application.InvoiceFinancialOwnershipResult> AuthReadAsync()
        {
            using var http = new HttpClient(new AccountReadHandler(this, "service:legacy-auth")) { BaseAddress = new Uri("https://accounting-proof.invalid") };
            var factory = new Mock<IHttpClientFactory>(MockBehavior.Strict);
            factory.Setup(x => x.CreateClient(AuthReader.HttpClientName)).Returns(http);
            var provider = new Mock<ILegacyServiceAccessTokenProvider>(MockBehavior.Strict);
            var issued = IssuerInstance.IssueService("legacy-auth", [AuthContract.ReadPermission], Clock.GetUtcNow()).Value;
            provider.Setup(x => x.GetAccessTokenAsync(It.IsAny<CancellationToken>())).Returns(ValueTask.FromResult<string?>(issued));
            var monitor = new Mock<IOptionsMonitor<JwtBearerOptions>>(MockBehavior.Strict);
            monitor.Setup(x => x.Get(JwtBearerDefaults.AuthenticationScheme)).Returns(new JwtBearerOptions
            {
                TokenValidationParameters = new TokenValidationParameters
                {
                    ValidateIssuerSigningKey = true,
                    IssuerSigningKey = publicKey,
                    ValidateIssuer = true,
                    ValidIssuer = jwt.Issuer,
                    ValidateAudience = true,
                    ValidAudience = jwt.Audience,
                    RequireSignedTokens = true,
                    ValidAlgorithms = [SecurityAlgorithms.RsaSha256]
                }
            });
            var environment = new Mock<IHostEnvironment>();
            environment.SetupGet(x => x.EnvironmentName).Returns("Testing");
            var authLive = new AuthLive(Config, environment.Object, factory.Object, provider.Object, Options.Create(jwt), monitor.Object, Clock);
            return await new AuthReader(Config, environment.Object, factory.Object, provider.Object, authLive, Clock)
                .ReadAsync(Ownership.OperationId);
        }

        public async Task ReadAndMintAsync()
        {
            var result = await AuthReadAsync();
            Assert.Equal(AuthStatus.Verified, result.Status);
            Assert.NotNull(result.Ownership);
            Capability = IssuerInstance.IssueQuotationInvoiceAttachment(result.Ownership.EmployeeSubject,
                result.Ownership, Clock.GetUtcNow(), 120).Value;
        }

        public QuotationHandler CreateQuotationHandler() => new(this);
        public async ValueTask DisposeAsync()
        {
            quoteFinancialHttp.Dispose(); services.Dispose(); IssuerInstance.Dispose(); key.Dispose();
            await requests.DisposeAsync(); await Quote.DisposeAsync(); await invoice.DisposeAsync();
        }

        private sealed class AccountReadHandler(Scenario owner, string subject) : HttpMessageHandler
        {
            protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
            {
                Assert.Equal(HttpMethod.Get, request.Method);
                Assert.Equal("accounting-proof.invalid", request.RequestUri!.Host);
                var segments = request.RequestUri.AbsolutePath.Split('/', StringSplitOptions.RemoveEmptyEntries);
                Assert.Equal(5, segments.Length);
                Assert.Equal("financial-ownership", segments[4]);
                var operation = Guid.ParseExact(segments[3], "D");
                var context = new DefaultHttpContext { User = Principal(subject, AuthContract.ReadPermission) };
                var controller = new AccountController(new InvoiceFinancialOwnershipStore(owner.invoice))
                { ControllerContext = new ControllerContext { HttpContext = context } };
                var result = await controller.ReadAsync(operation, cancellationToken);
                return Response(result.Result!);
            }
        }

        public sealed class QuotationHandler(Scenario owner) : HttpMessageHandler
        {
            public int PutCount { get; private set; }
            public bool LoseFirstPutResponse { get; set; }
            protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
            {
                Assert.Equal("quotation-proof.invalid", request.RequestUri!.Host);
                var parts = request.RequestUri.AbsolutePath.Split('/', StringSplitOptions.RemoveEmptyEntries);
                Assert.Equal("quotations", parts[0]);
                var quotationId = int.Parse(parts[1], CultureInfo.InvariantCulture);
                var context = new DefaultHttpContext { User = Principal("service:legacy-accounting", "legacy.quotations.update") };
                foreach (var header in request.Headers) context.Request.Headers[header.Key] = header.Value.ToArray();
                var expected = new DateTimeOffset(DateTime.ParseExact(request.Headers.GetValues("X-Expected-Modified-Date").Single(), "O", CultureInfo.InvariantCulture, DateTimeStyles.RoundtripKind));
                var controller = new QuotationController(owner.Repository, Mock.Of<IIdempotencyStore>(), Mock.Of<IAuthorizationService>(),
                    owner.workflow, owner.quoteAuthority, owner.Repository)
                { ControllerContext = new ControllerContext { HttpContext = context } };
                IActionResult result;
                if (request.Method == HttpMethod.Get)
                {
                    Assert.Equal(5, parts.Length);
                    Assert.Equal("invoice-completion", parts[2]);
                    Assert.Equal("operations", parts[3]);
                    var query = request.RequestUri.Query;
                    Assert.StartsWith("?invoiceId=", query);
                    result = await controller.GetInvoiceCompletionOperationAsync(quotationId, Guid.ParseExact(parts[4], "D"),
                        int.Parse(query["?invoiceId=".Length..], CultureInfo.InvariantCulture), expected, cancellationToken);
                }
                else
                {
                    Assert.Equal(HttpMethod.Put, request.Method);
                    Assert.Equal("decision", parts[2]);
                    PutCount++;
                    var body = await request.Content!.ReadFromJsonAsync<QuotationDecisionRequest>(Pascal, cancellationToken);
                    Assert.NotNull(body);
                    result = await controller.DecideQuotationAsync(quotationId, body, expected, cancellationToken);
                    if (LoseFirstPutResponse && PutCount == 1)
                    {
                        Assert.IsType<OkObjectResult>(result);
                        throw new HttpRequestException("synthetic post-commit response loss");
                    }
                }
                return Response(result);
            }
        }

        private static HttpResponseMessage Response(IActionResult result)
        {
            if (result is ObjectResult objectResult)
                return new((HttpStatusCode)(objectResult.StatusCode ?? 200)) { Content = JsonContent.Create(objectResult.Value, options: Pascal) };
            if (result is StatusCodeResult status) return new((HttpStatusCode)status.StatusCode);
            if (result is ForbidResult) return new(HttpStatusCode.Forbidden);
            if (result is UnauthorizedResult) return new(HttpStatusCode.Unauthorized);
            throw new InvalidOperationException("Unexpected actual controller action result.");
        }
    }

    private sealed class NullCache : IQuotationCache
    {
        public Task<T?> GetAsync<T>(string key, CancellationToken cancellationToken) where T : class => Task.FromResult<T?>(null);
        public Task SetAsync<T>(string key, T value, TimeSpan lifetime, CancellationToken cancellationToken) where T : class => Task.CompletedTask;
        public Task RemoveAsync(string key, CancellationToken cancellationToken) => Task.CompletedTask;
    }

    private sealed class RecordingOrders : IOrderDecisionClient
    {
        public List<(int Id, string Key)> Calls { get; } = [];
        public bool FailSecond { get; set; }
        public Task<OrderDecisionResult> TransitionAsync(int orderId, bool accepted, string idempotencyKey, CancellationToken cancellationToken)
        {
            Assert.True(accepted);
            Calls.Add((orderId, idempotencyKey));
            return Task.FromResult(FailSecond && orderId == 102 ? OrderDecisionResult.Unavailable : OrderDecisionResult.Completed);
        }
    }
}
