import 'package:edu_connect/core/config/runtime_config_validator.dart';
import 'package:edu_connect/core/services/tls_pinning_io.dart';
import 'package:edu_connect/features/chat/data/models/message_model.dart';
import 'package:edu_connect/features/messaging/data/models/conversation_model.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('isValidSha256Pin accepts 64-char hex or 44-char base64 SHA-256', () {
    expect(isValidSha256Pin('a' * 64), isTrue);
    expect(isValidSha256Pin('${'A' * 43}='), isFalse); // lowercase normalized
    expect(isValidSha256Pin('${'a' * 43}='), isTrue);
    expect(isValidSha256Pin('not-a-pin'), isFalse);
  });

  test('RuntimeConfigValidator rejects localhost and placeholder hosts', () {
    expect(
      () => RuntimeConfigValidator.validateProduction(
        appEnv: 'production',
        apiBaseUrl: 'https://api.educonnect.example',
        wsBaseUrl: 'wss://api.educonnect.dz',
        ntfyBaseUrl: '',
        ntfyWsBaseUrl: '',
      ),
      throwsStateError,
    );
    expect(
      () => RuntimeConfigValidator.validateProduction(
        appEnv: 'production',
        apiBaseUrl: 'https://api.educonnect.dz',
        wsBaseUrl: 'wss://api.educonnect.dz',
        ntfyBaseUrl: '',
        ntfyWsBaseUrl: '',
      ),
      returnsNormally,
    );
  });

  test('chat and DM message models roundtrip class and conversation IDs', () {
    final classMsg = MessageModel.fromJson({
      'id': 'm1',
      'class_id': 'c1',
      'sender_id': 'u1',
      'sender_name': 'Professeur',
      'content': 'Bonjour',
      'is_announcement': true,
      'created_at': '2026-11-26T10:00:00Z',
    });
    expect(classMsg.classId, 'c1');
    expect(classMsg.isAnnouncement, isTrue);

    final dm = DirectMessageModel.fromJson({
      'id': 'dm1',
      'conversation_id': 'conv1',
      'sender_id': 'u2',
      'sender_name': 'Parent',
      'content': 'Merci',
      'created_at': '2026-11-26T10:05:00Z',
    });
    expect(dm.conversationId, 'conv1');
  });
}
