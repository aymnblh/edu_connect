import 'package:flutter/foundation.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import 'dart:convert';
import 'dart:async';
import '../../../../core/services/api_service.dart';
import '../../../../core/services/app_secure_storage.dart';
import '../../../../core/constants/app_constants.dart';
import '../models/message_model.dart';

class ChatRepository {
  final ApiService _api = ApiService.instance;

  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _wsSub;
  final _controller = StreamController<MessageModel>.broadcast();

  Stream<MessageModel> get messageStream => _controller.stream;

  /// Load historical messages via REST
  Future<List<MessageModel>> getHistory(String classId) async {
    final data = await _api.get('/classes/$classId/messages') as List<dynamic>;
    return data
        .map((e) => MessageModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Connect to WebSocket room for real-time messages
  Future<void> connect(String classId) async {
    final token = await appSecureStorage.read(key: 'access_token');
    await _wsSub?.cancel();
    _wsSub = null;
    await _channel?.sink.close();
    _channel = null;
    final uri = Uri.parse('${AppConstants.wsBaseUrl}/classes/$classId/ws');
    final channel = WebSocketChannel.connect(uri);
    _channel = channel;
    channel.sink.add(jsonEncode({'type': 'auth', 'token': token ?? ''}));

    _wsSub = channel.stream.listen(
      (raw) {
        try {
          final json = jsonDecode(raw as String) as Map<String, dynamic>;
          if (json.containsKey('error')) {
            if (kDebugMode) {
              debugPrint('[WS] Error from server: ${json['error']}');
            }
            return;
          }
          final msg = MessageModel.fromJson(json);
          _controller.add(msg);
        } catch (e) {
          if (kDebugMode) debugPrint('[WS] Parse error: $e');
        }
      },
      onError: (e) {
        if (kDebugMode) debugPrint('[WS] Stream error: $e');
        if (identical(_channel, channel)) {
          _channel = null;
        }
      },
      onDone: () {
        if (kDebugMode) debugPrint('[WS] Connection closed');
        if (identical(_channel, channel)) {
          _channel = null;
        }
      },
    );
  }

  /// Report an inappropriate class message to school administrators.
  Future<void> reportMessage({
    required String classId,
    required String messageId,
    required String reason,
    String? details,
  }) async {
    final body = <String, dynamic>{'reason': reason};
    if (details != null && details.trim().isNotEmpty) {
      body['details'] = details.trim();
    }
    await _api.post('/classes/$classId/messages/$messageId/report', data: body);
  }

  /// Send a message via WebSocket after the connection was authenticated.
  Future<void> sendMessage({
    required String content,
    bool isAnnouncement = false,
  }) async {
    final channel = _channel;
    if (channel == null) {
      throw StateError('WebSocket is not connected');
    }
    channel.sink.add(jsonEncode({
      'content': content,
      'is_announcement': isAnnouncement,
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
    unawaited(_controller.close());
  }
}
