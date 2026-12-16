import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'

/** The shared frame for the sign in, register and password reset pages. */
export function AuthCard({ title, description, footer, children }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h1 className="text-2xl">{title}</h1>
        </CardTitle>
        {description ? <CardDescription>{description}</CardDescription> : null}
      </CardHeader>
      <CardContent>{children}</CardContent>
      {footer ? (
        <CardFooter className="flex-col items-start gap-2 text-sm">{footer}</CardFooter>
      ) : null}
    </Card>
  )
}
