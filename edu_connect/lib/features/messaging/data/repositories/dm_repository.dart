import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import '../../../../core/services/app_secure_storage.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import '../../../../core/services/api_service.dart';
import '../../../../core/constants/app_constants.dart';
import '../models/conversation_model.dart';

class MessagingContact {
  final String userId;
  final String fullName;
  final String role;
  final String? email;

  const MessagingContact({
    required this.userId,
    required this.fullName,
    required this.role,
    this.email,
  });

  factory MessagingContact.fromJson(Map<String, dynamic> json) {
    return MessagingContact(
      userId: json['user_id'] as String,
      fullName: json['full_name'] as String,
      role: json['role'] as String,
      email: json['email'] as String?,
    );
  }
}

class DmRepository {
  final ApiService _api = ApiService.instance;

  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _wsSub;
  final _messageController = StreamController<DirectMessageModel>.broadcast();

  Stream<DirectMessageModel> get messageStream => _messageController.stream;

  // ── Conversations ──────────────────────────────────────────────────────────

  /// Fetch all conversations the current user participates in.
  Future<List<ConversationModel>> getConversations() async {
    final data = await _api.get('/dm/conversations') as List<dynamic>;
    return data
        .map((e) => ConversationModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<List<MessagingContact>> getContacts() async {
    final data = await _api.get('/dm/contacts') as List<dynamic>;
    return data
        .map((e) => MessagingContact.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Create (or resume) a direct 1-to-1 conversation with [recipientId].
  Future<ConversationModel> createDirect({
    required String recipientId,
    String? initialMessage,
  }) async {
    final body = <String, dynamic>{'recipient_id': recipientId};
    if (initialMessage != null && initialMessage.isNotEmpty) {
      body['initial_message'] = initialMessage;
    }
    final data = await _api.post('/dm/conversations', data: body);
    return ConversationModel.fromJson(data as Map<String, dynamic>);
  }

  /// Send the same first message to several users as separate private DMs.
  Future<List<ConversationModel>> createBulk({
    required List<String> recipientIds,
    required String initialMessage,
  }) async {
    final data = await _api.post('/dm/conversations/bulk', data: {
      'recipient_ids': recipientIds,
      'initial_message': initialMessage,
    }) as List<dynamic>;
    return data
        .map((e) => ConversationModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Teacher broadcasts a message to all parents of a class.
  Future<ConversationModel> broadcast({
    required String classId,
    required String title,
    required String initialMessage,
  }) async {
    final data = await _api.post('/dm/conversations/broadcast', data: {
      'class_id': classId,
      'title': title,
      'initial_message': initialMessage,
    });
    return ConversationModel.fromJson(data as Map<String, dynamic>);
  }

  // ── Messages ───────────────────────────────────────────────────────────────

  /// Fetch message history for a conversation (REST fallback).
  Future<List<DirectMessageModel>> getMessages(String conversationId) async {
    final data = await _api.get('/dm/conversations/$conversationId/messages')
        as List<dynamic>;
    return data
        .map((e) => DirectMessageModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Send a message via HTTP (reliable fallback if WS is disconnected).
  Future<DirectMessageModel> sendHttp({
    required String conversationId,
    required String content,
  }) async {
    final data = await _api.post(
      '/dm/conversations/$conversationId/messages',
      data: {'content': content},
    );
    return DirectMessageModel.fromJson(data as Map<String, dynamic>);
  }

  /// Mark a conversation as read.
  Future<void> markRead(String conversationId) async {
    await _api.post('/dm/conversations/$conversationId/read', data: {});
  }

  // ── Moderation (Block & Report) ────────────────────────────────────────────

  Future<Set<String>> getBlockedUserIds() async {
    final data = await _api.get('/dm/blocks') as List<dynamic>;
    return data
        .map((e) => (e as Map<String, dynamic>)['blocked_user_id'] as String)
        .toSet();
  }

  Future<void> blockUser(String userId) async {
    await _api.post('/dm/blocks/$userId', data: {});
  }

  Future<void> unblockUser(String userId) async {
    await _api.delete('/dm/blocks/$userId');
  }

  Future<void> reportMessage({
    required String conversationId,
    required String reportedUserId,
    String? messageId,
    required String reason,
    String? details,
  }) async {
    final body = <String, dynamic>{
      'reported_user_id': reportedUserId,
      'reason': reason,
    };
    if (messageId != null && messageId.isNotEmpty) {
      body['message_id'] = messageId;
    }
    if (details != null && details.trim().isNotEmpty) {
      body['details'] = details.trim();
    }
    await _api.post('/dm/conversations/$conversationId/reports', data: body);
  }

  // ── WebSocket ──────────────────────────────────────────────────────────────

  Future<void> connect(String conversationId) async {
    final token = await appSecureStorage.read(key: 'access_token');
    await _wsSub?.cancel();
    _wsSub = null;
    await _channel?.sink.close();
    _channel = null;
    final uri = Uri.parse(
        '${AppConstants.wsBaseUrl}/dm/conversations/$conversationId/ws');
    final channel = WebSocketChannel.connect(uri);
    _channel = channel;
    channel.sink.add(jsonEncode({'type': 'auth', 'token': token ?? ''}));

    _wsSub = channel.stream.listen(
      (raw) {
        try {
          final json = jsonDecode(raw as String) as Map<String, dynamic>;
          if (json.containsKey('error')) {
            if (kDebugMode) debugPrint('[DM WS] Error: ${json['error']}');
            return;
          }
          final msg = DirectMessageModel.fromJson(json);
          _messageController.add(msg);
        } catch (e) {
          if (kDebugMode) debugPrint('[DM WS] Parse error: $e');
        }
      },
      onError: (e) {
        if (kDebugMode) debugPrint('[DM WS] Stream error: $e');
        if (identical(_channel, channel)) {
          _channel = null;
        }
      },
      onDone: () {
        if (kDebugMode) debugPrint('[DM WS] Connection closed');
        if (identical(_channel, channel)) {
          _channel = null;
        }
      },
    );
  }

  Future<void> sendWs(String content) async {
    final channel = _channel;
    if (channel == null) {
      throw StateError('WebSocket is not connected');
    }
    channel.sink.add(jsonEncode({
      'content': content,
    }));
  }

  void disconnect() {
    unawaited(_wsSub?.cancel());
    _wsSub = null;
    unawaited(_channel?.sink.close());
    _channel = null;
  }

  void dispose() {
    disconnect();
    unawaited(_messageController.close());
  }
}
