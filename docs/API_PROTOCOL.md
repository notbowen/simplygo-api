# SimplyGo API Protocol (Reverse-Engineered from `apk/app.xapk`)

This document summarizes the SimplyGo backend HTTP protocol reverse-engineered from `apk/app.xapk` (version `9.33.2`, versionCode `447`), with every finding traced to concrete entries, classes, and methods inside the APK.

---

## 1. Analyzed Artifact & Architecture

| Property | Value | Source in `apk/app.xapk` |
|---|---|---|
| Package Name | `sg.com.transitlink` | `manifest.json` (`package_name`) |
| App Name | `SimplyGo` | `manifest.json` (`name`) |
| Version | `9.33.2` (`version_code`: `447`) | `manifest.json` |
| SDK Levels | `min_sdk_version`: `29`, `target_sdk_version`: `36` | `manifest.json` |
| XAPK Format | XAPK v2 (`total_size`: `62,504,836` bytes) | `manifest.json` |
| Split APKs | `sg.com.transitlink.apk` (base), `config.arm64_v8a.apk`, `config.en.apk`, `config.xxhdpi.apk` | `manifest.json` (`split_apks`) |
| DEX Files | `classes.dex`, `classes2.dex`, `classes3.dex`, `classes4.dex` | `sg.com.transitlink.apk` |

### Networking & TLS Stack (`classes3.dex`)
- **HTTP/Serialization Stack**: Retrofit2 + OkHttp3 + RxJava2 + Gson (`com.thoughtworks.ezlink.data.source.remote.RemoteDataSource`, `RemoteDataSourceProvider`, `RemoteDataSourceModule`).
- **TLS / Certificate Pinning**: `RemoteDataSourceModule_ProvideOkHttpClientFactory` constructs a standard `OkHttpClient.Builder` without an `okhttp3.CertificatePinner`. Standard system CA TLS validation applies.

---

## 2. Discovered Base URLs (`classes3.dex`)

Verified in `DaggerAppComponent$AppComponentImpl.<init>`, `RemoteDataSourceModule_Provide*RetrofitFactory.get()`, and `RemoteDataSource.<init>`:

| Retrofit Provider Factory (`classes3.dex`) | Base URL | Hosted Retrofit Interfaces / Purpose |
|---|---|---|
| `RemoteDataSourceModule_ProvideRetrofitFactory` | `https://simplygobff.ezlink.com.sg/` | **Primary SimplyGo BFF**: `AppApi`, `UserApi`, `OtpApi`, `CardApi`, `EWalletApi`, `EZPayApi`, `SOFApi`, `MsgCenterApi`, `SettingsApi`, `SimplyGoAccountSyncApi`, `CampaignsApi`, `FamilyFeatureApi`, `TLApi`, `TransitLinkEGuideApi`, `TransitLinkEServiceApi`, `CimbApi`, `MtmApi` |
| `RemoteDataSourceModule_ProvideTlAbtRetrofitFactory` | `https://simplygobff.ezlink.com.sg/tl/abtapp/` | `TransitLinkAbtApi`, `ConcessionPassApi` |
| `RemoteDataSourceModule_ProvideTlTsjRetrofitFactory` | `https://simplygobff.ezlink.com.sg/tl/tsj/` | `TransitLinkTsjApi` |
| `RemoteDataSourceModule_ProvideTlSimplyGoRetrofitFactory` | `https://simplygobff.ezlink.com.sg/simplygo/` | `ConcessionCardApi` |
| `RemoteDataSourceModule_ProvideMyTransportRetrofitFactory` | `https://mtmproxy.ezlink.com.sg/` | `MyTransportApi` |
| `RemoteDataSourceModule_ProvideXMLRetrofitFactory` | `http://arrtimes.smrt.wwprojects.com/` | `SOAPClient` (SMRT XML arrival times) |
| `RemoteDataSourceModule_ProvideGooglePlacesRetrofitFactory` | `https://places.googleapis.com/` | Auxiliary Google Places API |
| `RemoteDataSourceModule_ProvideGoogleRoutesRetrofitFactory` | `https://routes.googleapis.com/` | Auxiliary Google Routes API |

### Note on Legacy TransitLink HMAC Auth (`Utility.encodeHmacSHA256` / `TLApi.tlLogin`)
- `com.thoughtworks.ezlink.transitlink.utility.Utility.encodeHmacSHA256` (`classes3.dex`) contains legacy `amx e62e7c778eed4b5ba220a8d3c512a555:...` HMAC-SHA256 request-signing strings (`HmacSHA256`, `hbssWNf65LyAuYomc4HQTzopBw0MPOY/llZ54mTeKNM=`), and `RemoteDataSource$TLApi.tlLogin` exists as a Retrofit interface method.
- Bytecode inspection across `classes.dex`–`classes4.dex` confirms that neither `encodeHmacSHA256` nor `tlLogin` is wired into the `OkHttpClient` pipeline or invoked in the active `9.33.2` login/card flows. All active Retrofit clients in `DaggerAppComponent` share the single `OkHttpClient` created by `RemoteDataSourceModule_ProvideOkHttpClientFactory` with `RefreshTokenInterceptor`.

---

## 3. Required HTTP Headers & JSON Conventions (`classes3.dex`)

### HTTP Request Headers
Verified in `RefreshTokenInterceptor.a` (main request interceptor) and `RefreshTokenInterceptor.b` (refresh-token request builder):

| Header | Value / Format | Notes |
|---|---|---|
| `Content-Type` | `application/json` | Emitted on **all** BFF requests, including `GET`. |
| `Accept` | `application/json,image/*` | Emitted on **all** BFF requests, including `GET`. |
| `X-AUTH-TOKEN` | `<access_token>` | Explicitly sent as `""` (empty string) when unauthenticated. |
| `X-CLIENT-ID` | `<client_id>` | Explicitly sent as `""` (empty string) when unauthenticated. |
| `X-APP-TYPE` | `ANDROID` | Uppercase in header; note `AppApi.getAppStatus` path param uses lowercase `"android"`. |
| `X-APP-VERSION` | `9.33.2` | Matches `manifest.json` `version_name`. |
| `X-DEVICE-MODEL` | `<Build.MANUFACTURER> <Build.MODEL>` | e.g. `Google Pixel 7`. |
| `X-OS-VERSION` | `Android <Build.VERSION.RELEASE> ( API <Build.SDK_INT>)` | Note leading space before `API`: e.g. `Android 14 ( API 34)`. |

### Gson Serialization / Deserialization Conventions
Verified in `RemoteDataSourceModule_ProvideGsonFactory` and `RemoteDataSourceProvider$1`:
- **Field Naming Policy**: `FieldNamingPolicy.LOWER_CASE_WITH_UNDERSCORES` (unless overridden by `@SerializedName`).
- **Null Handling**: Gson omits `null` fields on serialization by default; request payloads strip keys with `None`/`null` values.
- **Date Adapter**: `RemoteDataSourceProvider$1.deserialize` parses `"yyyy-MM-dd HH:mm:ss"` in `UTC`.

---

## 4. Response & Error Envelopes (`classes3.dex`)

### Standard Response Envelope (`Response.java`)
`com.thoughtworks.ezlink.data.source.remote.Response<D>` wraps most BFF endpoints:
```json
{
  "code": "200",
  "message": "Success",
  "data": ...
}
```
- `code` has `@SerializedName(value="code", alternate={"status_code"})`.
- `message` has `@SerializedName(value="message", alternate={"status_text"})`.
- `data` holds the typed endpoint payload `D` (or `null` on endpoints returning `Response<Object>` such as OTP/logout).

### Special Envelopes
- **`GET v2/cards` (`CardEntityResponseV2.kt`)**: Returns `{ "code": "...", "message": "...", "error": [...], "data": { "all_cards": [...], "failed": [...], "success": [...] } }`. Non-empty `error` or non-`200` `code` indicates an error.
- **`GET session_validity` (`AppApi.verifySessionValidity`)**: Returns raw `Object` JSON on 2xx without requiring the `{code, message, data}` wrapper.

### HTTP Error Parsing (`RemoteException.java`)
- `RemoteException.httpError` creates `RemoteAuthException` on HTTP `401` and `RemoteException` on other non-2xx statuses.
- Attempts to parse the raw response body as `Response` to extract `errorCode` (`code` / `status_code`), `errorMessage` (`message` / `status_text`), and `data`.

---

## 5. Authentication, 2FA/OTP & Token Refresh Flows

### Login & 2FA / New-Device Challenge Flow
Verified in `RemoteDataSource$UserApi.login`, `TfaAuthorizeRequest.java`, `UserEntity.java`, `LoginDialogFragment.login$lambda$31$lambda$30`, and `TfaLoginPresenterV2$authorize$4.handleError`:
1. Call `POST v2/users/login` with `TfaAuthorizeRequest`:
   ```json
   {
     "mobile_or_email": "...",
     "password": "...",
     "device_id": "<uuid-or-device-id>",
     "device_name": "Google Pixel 7",
     "pin_code": "123456"
   }
   ```
   (`pin_code` is omitted on the initial attempt.)
2. **Success (`200`)**:
   - Inspect `data` (`UserEntity`).
   - If `tfa == true` or `is_ezl3_user == false`, OTP verification is still required via `pin_code` on a subsequent `POST v2/users/login` (do not treat partial response as a finalized authenticated session).
   - Otherwise, persist `access_token`, `client_id`, and `refresh_token`.
3. **Challenge Error (`code` in `{"E412", "E451"}`)**:
   - Indicates 2FA / new-device OTP verification is required.
   - `error.data` (when a string) may carry a temporary `client_id` used only during the challenge flow.
   - Request an OTP via `POST v1/mobile-otp` (`{"mobile": "..."}`) or `POST v1/email-otp` (`{"email": "...", "check_availability": false}`).
   - Re-submit `POST v2/users/login` with the same `device_id`, `device_name`, and `pin_code` set to the received OTP.

### Automatic 401 Token Refresh (`RefreshTokenInterceptor.intercept`)
Verified in `RefreshTokenInterceptor.intercept` and `RefreshTokenInterceptor.b`:
1. **Excluded Endpoints**: Never auto-refreshed on `401`:
   - `v1/user/refresh_token`
   - `v2/users/login`
   - `v1/app/.../status`
   - `v1/mobile-otp`
   - `v1/email-otp`
2. **Eligibility**: On HTTP `401` for any other endpoint, refresh runs only if:
   - The session has both non-empty `client_id` and `refresh_token`, **and**
   - The failed request's `X-AUTH-TOKEN` matches the current `session.access_token`.
3. **Refresh Request**:
   - `POST https://simplygobff.ezlink.com.sg/v1/user/refresh_token`
   - Body (`RefreshTokenRequest.java`):
     ```json
     {
       "access_token": "<current_access_token>",
       "client_id": "<client_id>",
       "refresh_token": "<refresh_token>"
     }
     ```
4. **Retry**:
   - On HTTP `200`, parse `Response<RefreshTokenResponse>` -> `data.access_token`.
   - Update `session.access_token` and retry the original request **once** with the updated `X-AUTH-TOKEN`.
   - On non-200, invalid JSON, or missing/empty `data.access_token`, fail immediately with an auth error without retrying.

---

## 6. Prioritized Endpoint Reference & Schemas

All paths are relative to `https://simplygobff.ezlink.com.sg/`.

### 6.1 App & Session Endpoints (`AppApi`, `UserApi`, `OtpApi`)

| Endpoint | Method | Request | Response `data` | Evidence (`classes3.dex`) |
|---|---|---|---|---|
| `v1/app/{app_type}/{version_no}/status` | `GET` | Path: `app_type="android"`, `version_no="9.33.2"` | `AppStatusResponse`: `ezl_tl_merged` (bool), `force_update` (bool), `normal_update` (bool), `latest_version` (str), `update_desc` (str) | `RemoteDataSource$AppApi.getAppStatus`, `RemoteDataSource.M0`, `AppStatusResponse.kt` |
| `v2/users/login` | `POST` | `TfaAuthorizeRequest`: `mobile_or_email`, `password`, `device_id`, `device_name`, optional `pin_code` | `UserEntity` | `RemoteDataSource$UserApi.login`, `TfaAuthorizeRequest.java`, `UserEntity.java` |
| `v1/mobile-otp` | `POST` | `MobileOtpRequest`: `mobile` | `Object` (`null` allowed) | `RemoteDataSource$OtpApi.sendMobileOtp`, `MobileOtpRequest.java` |
| `v1/email-otp` | `POST` | `EmailOtpRequest`: `email`, `check_availability` (bool) | `Object` (`null` allowed) | `RemoteDataSource$OtpApi.sendEmailOtp`, `EmailOtpRequest.java` |
| `v1/user/refresh_token` | `POST` | `RefreshTokenRequest`: `access_token`, `client_id`, `refresh_token` | `RefreshTokenResponse`: `access_token` | `RefreshTokenInterceptor.b`, `RefreshTokenRequest.java`, `RefreshTokenResponse.java` |
| `session_validity` | `GET` | None | Raw JSON `Object` (no `{code, message, data}` wrapper required) | `RemoteDataSource$AppApi.verifySessionValidity` |
| `v1/users/profile` | `GET` | None | `UserEntity` | `RemoteDataSource$UserApi.getProfile`, `UserEntity.java` |
| `v1/user/logout` | `POST` | None | `Object` (`null` allowed) | `RemoteDataSource$UserApi.logout` |

#### `UserEntity` Fields (`UserEntity.java`)
- Auth/Device: `client_id`, `access_token` (Java field `token`), `refresh_token`, `device_id`, `device_name`
- Profile: `email`, `mobile_number`, `nric_fin` (Java field `nricOrFin`), `first_name`, `last_name`, `birthday`, `address`, `postal_code`
- Flags: `tfa`, `is_ezl3_user`, `kyc_myinfo`, `card_protection`, `marketing_flag`, `abt_transaction_notification_flag`, `mobile_overwritten`, `fwd_email`, `fwd_sms`, `fwd_phone`

---

### 6.2 Cards & Balances Endpoints (`CardApi`)

| Endpoint | Method | Parameters | Response `data` | Evidence (`classes3.dex`) |
|---|---|---|---|---|
| `v2/cards` | `GET` | None | Top-level `CardEntityResponseV2`: `code`, `message`, `error`, `data: {all_cards, failed, success}` (`list[CardEntity]`) | `RemoteDataSource$CardApi.getCardsV2`, `CardEntityResponseV2.kt` |
| `v1/cards` | `GET` | None | `list[CardEntity]` | `RemoteDataSource$CardApi.getCards` |
| `v1/card/detail` | `GET` | Query: `can`, `card_type` (`ABT`/`CBT`/`EMV`), `force_fetching` (`bool`) | `CardDetailEntity`: `amount`, `atu_status: {arn, atu_status}`, `card_info: CardEntity`, `card_transactions: list[TransactionEntity]` | `RemoteDataSource$CardApi.getCardDetail`, `CardDetailEntity.java`, `TransactionEntity.java`, `ATUStatus.java` |
| `v2/card/{can}/status` | `GET` | Path: `can` | `CardStatus`: `expired`, `requires_pg_consent`, `status_category`, `status_message`, `type` | `RemoteDataSource$CardApi.getCardStatusV2`, `CardStatus.java` |
| `v1/card/{can}/status` | `GET` | Path: `can` | `CardStatus` | `RemoteDataSource$CardApi.getCardStatus`, `CardStatus.java` |
| `v1/card/atu` | `GET` | Query: `can` | `AtuResponse`: `atu_amount` (int), `sof_card` (`SOFEntity`) | `RemoteDataSource$CardApi.atu`, `AtuResponse.java`, `SOFEntity.java` |
| `v1/card/abt/atu_status` | `GET` | Query: `can` | `ATUStatus`: `arn`, `atu_status` | `RemoteDataSource$CardApi.getABTATUStatus`, `ATUStatus.java` |

#### `CardEntity` Type Resolution (`CardEntityExtensionKt.r`)
- Reads `CardEntity.type` (`"type"` in JSON):
  - `"CBT"` -> `CBT`
  - `"EMV"` -> `EMV`
  - Otherwise (including `"ABT"` or absent) -> `ABT`

#### `CardEntity` Key Fields (`CardEntity.java`)
`can`, `card_name`, `card_type`, `card_type_id`, `pg_card_type_id`, `type`, `balance`, `available_balance`, `balance_status`, `card_status`, `card_status_desc`, `status_category`, `status_message`, `auto_top_up`, `topup_amount`, `belongs_to_user`, `expired`, `expiry_date`, `added_date`, `created_at`, `last_txn_at`, `tokenized_date`, `is_tokenized`, `is_temporary`, `is_nfc_sim_can`, `is_pbw_transit`, `masked_pan`, `related_bank_card`, `requires_pg_consent`, `tappable`, `estimated_fare`, `error_code`, `case_subtype`, `report_date`, `sync_status`, `sync_start_at`, `unfinished_paylah_msg_id`, `profile_type` (`code`, `name`, `short_desc`, `long_desc`).

#### `TransactionEntity` Fields (`TransactionEntity.java`, inside `CardDetailEntity.card_transactions`)
`ptc`, `acquirer_id`, `agent_id`, `txn_amt`, `autoload_amt`, `autoload_disable_sent`, `txn_datetime`, `display_txn_amt`, `display_txn_datetime`, `merchant_name`, `message_type`, `rem_value`, `txn_category`.

---

### 6.3 Card Transactions V5 Endpoints (`CardApi`)

| Endpoint | Method | Request Body | Response `data` | Evidence (`classes3.dex`) |
|---|---|---|---|---|
| `v5/abt/{canId}/transactions` | `POST` | `AbtTransactionRequestV5`: `start_date`, `end_date` (`yyyyMMdd`), `card_created_date`, `last_txn_date`, `tokenized_date`, `fetch_all` (bool) | `AbtTransactionResponseV5`: `next_query_detail`, `transactions_by_date: [{date, transactions: [AbtTransaction]}]` | `RemoteDataSource$CardApi.getAbtTransactionsV5`, `AbtTransactionRequestV5.kt`, `AbtTransactionResponseV5.kt` |
| `v5/cbt/{canId}/transactions` | `POST` | `CbtTransactionRequestV5`: `start_date`, `end_date` (`yyyyMMdd`) | `CbtTransactionResponseV5`: `next_query_detail`, `transactions_by_date: [{date, transactions: [CbtTransaction]}]` | `RemoteDataSource$CardApi.getCbtTransactionsV5`, `CbtTransactionRequestV5.kt`, `CbtTransactionResponseV5.kt` |
| `v5/emv/{ltaToken}/transactions` | `POST` | `EmvTransactionRequestV5`: `start_date`, `end_date` (`yyyyMMdd`); `ltaToken` uses `card.can` in app | `EmvTransactionResponseV5`: `next_query_detail`, `transactions_by_date: [{date, transactions: [EmvTransaction]}]` | `RemoteDataSource$CardApi.getEmvTransactionsV5`, `EmvTransactionRequestV5.kt`, `EmvTransactionResponseV5.kt`, `CardDetailsViewModel` |

#### Date Format Note (`CardDetailsViewModel$fetchTransactions$1.invokeSuspend$lambda$1`)
- All V5 transaction request date fields use `yyyyMMdd`.
- `CardEntity.tokenized_date` arrives in `ddMMyyyy` format (e.g. `"25032024"`) and is converted to `yyyyMMdd` (`"20240325"`) before sending `tokenized_date` in `AbtTransactionRequestV5`.

#### V5 Pagination Cursor (`AbtNextQueryDetail` / `CbtNextQueryDetail` / `EmvNextQueryDetail`)
`start_date`, `end_date`, `card_created_date`, `last_txn_date`, `tokenized_date`, `fetch_all`.

#### V5 Transaction Fields (`AbtTransaction`, `CbtTransaction`, `EmvTransaction`)
- Common fields: `admin_fee_display_desc`, `bank_authorized_date`, `bank_tax_ref_no`, `can`, `card_admin_fee`, `category_description`, `claimable_transaction`, `discount`, `entry_location_id`, `entry_location_name`, `entry_transaction_date`, `exit_location_id`, `exit_location_name`, `exit_transaction_date`, `fare`, `is_claimable_transaction`, `is_physical_card`, `lta_posted_amount`, `mcc_description`, `merchant_name`, `method_of_card_admin_fee_application`, `no`, `pass_usage_journey`, `physical_card`, `posted_date`, `raw_amount`, `status`, `surcharge`, `th_fund_issuer_authorized_date`, `token_id`, `trips` (`list[TransactionTripV5]`), `txn_category`, `txn_display_time`, `txn_type`, `type`.
- Variant field names across card types:
  - `AbtTransaction`: uses `display_txn_amount`, plus `host_tid`, `retrieval_ref`, `stan`.
  - `CbtTransaction`: uses `display_txn_amt` and `display_txn_datetime`.
  - `EmvTransaction`: uses `display_txn_amt`.
- `TransactionTripV5`: `bus_direction`, `bus_service_no`, `claimable_transaction`, `discount`, `entry_location_id`, `entry_location_name`, `entry_transaction_date`, `exit_location_id`, `exit_location_name`, `exit_transaction_date`, `fare`, `is_claimable_transaction`, `mcc_description`, `no`, `ori_alighting_bus_stop_code`, `ori_boarding_bus_stop_code`, `pass_usage`, `status`, `surcharge`, `surcharge_reason`, `taba_bus_service_no`, `token_id`, `transaction_type`, `trip_auto_complete`, `uid`.

---

### 6.4 E-Wallet Endpoints (`EWalletApi`)

| Endpoint | Method | Request | Response `data` | Evidence (`classes3.dex`) |
|---|---|---|---|---|
| `v1/ewallets` | `GET` | None | `list[EWalletEntity]` | `RemoteDataSource$EWalletApi.getEWalletList`, `EWalletEntity.java` |
| `v1/ewallet/{ewallet_id}` | `GET` | Path: `ewallet_id` | `EWalletEntity` | `RemoteDataSource$EWalletApi.getEWallet`, `EWalletEntity.java` |
| `v1/ewallet/{ewallet_id}/transactions` | `POST` | Path: `ewallet_id`; Body `EWalletTransactionsRequest`: `start_date`, `end_date`, `filter`, `pagination: {page_no, page_size, from_date, to_date}` | `EWalletTransactionsResponse`: `wallet_data: {page_no, wallet: EWalletEntity, transactions: list[EWalletTransaction]}`, `query: {current_from_date, current_to_date, start_date, end_date, pagination}` | `RemoteDataSource$EWalletApi.getEWalletTransactions`, `EWalletTransactionsRequest.java`, `EWalletTransactionsResponse.java`, `EWalletData.java`, `EWalletQuery.java`, `EWalletPagination.java`, `EWalletTransaction.kt` |

#### `EWalletEntity` Fields (`EWalletEntity.java`)
`ewallet_id`, `can`, `dcan`, `name`, `status`, `pba_status`, `actual_balance`, `actual_balance_in_dollar`, `available_balance`, `available_balance_in_dollar`, `expiry_date`, `safety_toggle`, `safety_toggle_at`.

#### `EWalletTransaction` Fields (`EWalletTransaction.kt`)
`acquirer_id`, `amount`, `display_date` (Kotlin `displayDate` via `LOWER_CASE_WITH_UNDERSCORES`), `display_time` (`displayTime`), `display_txn_amt`, `display_txn_date_time`, `foreign_amount`, `foreign_currency_code`, `fx_quote_price`, `host_tid`, `today`, `master_card_data` (`auth_date`, `base_currency_amount`, `base_currency_code`, `foreign_amount`, `foreign_currency_code`, `processing_fee`), `mcc_description`, `merchant_name`, `payment_provider`, `stan`, `status`, `temp_txn_date_time` (`tempTxnDateTime`), `third_party_ref`, `retrieval_ref`, `debit_credit`, `txn_date_time`, `txn_type`.

---

### 6.5 Notification Center Endpoints (`MsgCenterApi`)

| Endpoint | Method | Parameters | Response `data` | Evidence (`classes3.dex`) |
|---|---|---|---|---|
| `v1/notification-center/users/{client_id}/unread-count` | `GET` | Path: `client_id` | `InboxUnreadResponse`: `unread_count` (int) | `RemoteDataSource$MsgCenterApi.fetchInboxUnread`, `InboxUnreadResponse.kt` |
| `v1/notification-center/users/{client_id}/latest-notifications` | `GET` | Path: `client_id` | `list[NotificationMsg]`: `id`, `title`, `content`, `date`, `has_read`, `bonus_push_notification_id`, `generic_push_notification_id`, `marketing_push_notification_id` | `RemoteDataSource$MsgCenterApi.fetchLatestNotifications`, `NotificationMsg.kt` |
