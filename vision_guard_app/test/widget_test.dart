
import 'package:flutter_test/flutter_test.dart';
import 'package:vision_guard_app/main.dart';

void main() {
  testWidgets('Vision Guard welcome screen test',
      (WidgetTester tester) async {

    await tester.pumpWidget(const VisionGuardApp());

    // Check welcome screen
    expect(find.text('VISION GUARD'), findsOneWidget);
    expect(find.text('YOUR SAFETY MATTERS'), findsOneWidget);
    expect(find.text('Get Started'), findsOneWidget);

    // Open login and signup screen
    await tester.tap(find.text('Get Started'));
    await tester.pumpAndSettle();

    // Check authentication screen
    expect(find.text('Welcome Back!'), findsOneWidget);
    expect(find.text('Login'), findsWidgets);
    expect(find.text('Sign Up'), findsOneWidget);
  });
}
